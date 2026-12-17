"""Motor de sinistros: os 8 passos, do dado recebido ao pagamento e notificação.

01 Dados recebidos → 02 Validação → 03 Processamento → 04 Indicador P30 → 05 Comparação com limiar →
06 Activação → 07 Cálculo e evidência → 08 Pagamento e notificação.
A decisão usa sempre a versão das regras com que a apólice foi emitida.
"""

from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.dominio.cenarios import CENARIOS, leituras_cenario, leituras_confirmacao
from app.dominio.formatacao import kz, pct
from app.dominio.qualidade import validar_observacoes
from app.dominio.regras import calcular_indemnizacao
from app.modelos import Apolice, Decisao, Pagamento, Utilizador
from app.servicos import auditoria, eventos, notificacoes, produto


class OperacaoInvalida(Exception):
    pass


def _d(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def carregar_cenario(db: Session, a: Apolice, cenario: str, actor: str, config: dict) -> tuple[str, str | None]:
    """Envia as leituras do cenário controlado pelo mesmo serviço de recepção de eventos."""
    if cenario not in CENARIOS:
        raise OperacaoInvalida(f"Cenário desconhecido: «{cenario}». Disponíveis: {', '.join(CENARIOS)}.")
    fonte = f"cenario_{cenario}"
    for dia, valor in leituras_cenario(cenario, a.janela_inicio):
        eventos.receber(db, eventos.PedidoEvento(fonte=fonte, tipo="precipitacao_diaria", regiao=a.regiao, data=dia,
                                                 valor_mm=valor, dataset=f"Cenário controlado — {CENARIOS[cenario]['nome']}"),
                        actor, config)
    confirmacao = None
    if CENARIOS[cenario].get("confirmacao"):
        confirmacao = f"{fonte}_confirmacao"
        for dia, valor in leituras_confirmacao(cenario, a.janela_inicio):
            eventos.receber(db, eventos.PedidoEvento(fonte=confirmacao, tipo="precipitacao_diaria", regiao=a.regiao,
                                                     data=dia, valor_mm=valor, dataset="Cenário controlado — fonte de confirmação"),
                            actor, config)
    return fonte, confirmacao


def executar(db: Session, a: Apolice, actor: str, *, cenario: str | None = None,
             fonte_principal: str | None = None, fonte_confirmacao: str | None = None) -> tuple[Decisao, bool]:
    """Devolve (decisão, duplicada). Uma decisão por apólice, janela e fonte; repetir devolve a existente."""
    activa = produto.config_activa(db).conteudo
    regras = produto.config_versao(db, a.config_versao).conteudo  # regras congeladas na apólice
    if cenario:
        fonte_principal, fonte_confirmacao = carregar_cenario(db, a, cenario, actor, activa)
    else:
        fontes = activa.get("fontes", {})
        fonte_principal = fonte_principal or fontes.get("principal", "chirps")
        fonte_confirmacao = fonte_confirmacao or fontes.get("confirmacao")

    chave = f"{a.numero}|{a.janela_inicio.isoformat()}|{fonte_principal}"
    existente = db.scalars(select(Decisao).where(Decisao.chave_evento == chave)).first()
    if existente:
        auditoria.registar(db, actor=actor, accao="DECISAO_DUPLICADA_BLOQUEADA", entidade="decisao", entidade_id=existente.id,
                           estado_anterior=existente.estado, estado_novo=existente.estado, evidencia={"chave": chave})
        db.commit()
        return existente, True

    dias = (a.janela_fim - a.janela_inicio).days + 1
    leituras = eventos.serie(db, fonte_principal, a.regiao, a.janela_inicio, a.janela_fim)
    p30_conf = None
    nota_conf = "sem fonte de confirmação"
    if fonte_confirmacao:
        conf = eventos.serie(db, fonte_confirmacao, a.regiao, a.janela_inicio, a.janela_fim)
        q_conf = validar_observacoes([o.valor_mm for o in conf], regras, dias)
        if q_conf.aprovado:
            p30_conf = q_conf.p30
            nota_conf = f"{fonte_confirmacao}: P30 = {p30_conf:.0f} mm"
        else:
            nota_conf = f"{fonte_confirmacao}: dados incompletos, não usada na comparação"
    q = validar_observacoes([o.valor_mm for o in leituras], regras, dias, p30_conf)
    calc = calcular_indemnizacao(a.capital, q.p30, regras)
    janela_txt = f"{_d(a.janela_inicio)} a {_d(a.janela_fim)}"
    fontes_usadas = sorted({f"{o.fonte} ({o.dataset}) v{o.versao}" for o in leituras})

    passos = [
        {"n": 1, "nome": "Dados recebidos", "estado": "ok" if leituras else "alerta",
         "texto": f"{len(leituras)} leituras diárias de {fonte_principal} para {janela_txt}", "fontes": fontes_usadas},
        {"n": 2, "nome": "Validação", "estado": "ok" if q.aprovado else "alerta",
         "texto": (f"Completude {q.completude_pct:.0f}% (mínimo {regras['qualidade_dados']['completude_minima_pct']}%); {nota_conf}"
                   if q.aprovado else " ".join(q.motivos))},
    ]
    if not q.aprovado:
        estado = "PENDENTE_OPERADOR"
        explicacao = ("Qualidade mínima dos dados não cumprida: " + " ".join(q.motivos) +
                      " O pagamento automático fica bloqueado e o caso segue para o Operador.")
        passos += [{"n": n, "nome": nome, "estado": "bloqueado", "texto": "Não executado: dados sem qualidade mínima"}
                   for n, nome in [(3, "Processamento"), (4, "Indicador P30"), (5, "Comparação com limiar"),
                                   (6, "Activação"), (7, "Cálculo e evidência")]]
        passos.append({"n": 8, "nome": "Pagamento e notificação", "estado": "bloqueado", "texto": "Pendente — Operador"})
        montante, nivel, taxa = 0.0, "indeterminado", 0.0
    else:
        estado = "PAGAMENTO_PENDENTE" if calc.activada else "SEM_INDEMNIZACAO"
        explicacao = calc.decisao
        montante, nivel, taxa = calc.montante, calc.nivel, calc.taxa
        passos += [
            {"n": 3, "nome": "Processamento", "estado": "ok", "texto": f"Série agregada para a janela de {dias} dias ({janela_txt})"},
            {"n": 4, "nome": "Indicador P30", "estado": "ok", "texto": f"P30 = {calc.p30:.0f} mm"},
            {"n": 5, "nome": "Comparação com limiar", "estado": "ok", "texto": f"{calc.limiar_comparado} · faixa {calc.condicao}"},
            {"n": 6, "nome": "Activação", "estado": "ok" if calc.activada else "alerta",
             "texto": f"Evento coberto: nível {calc.nivel_nome}" if calc.activada else "Sem activação de indemnização"},
            {"n": 7, "nome": "Cálculo e evidência", "estado": "ok",
             "texto": f"{pct(calc.taxa)} × {kz(a.capital)} = {kz(calc.montante)}" if calc.activada else "Indemnização = 0 Kz"},
            {"n": 8, "nome": "Pagamento e notificação", "estado": "pendente" if calc.activada else "nao_aplicavel",
             "texto": "A aguardar aprovação do Operador" if calc.activada else "Sem pagamento · cliente notificado"},
        ]

    d = Decisao(chave_evento=chave, apolice_id=a.id, fonte=fonte_principal, p30=q.p30, nivel=nivel, taxa=taxa,
                montante=montante, estado=estado, qualidade=q.to_dict(), passos=passos, explicacao=explicacao,
                config_versao=a.config_versao)
    db.add(d)
    db.flush()
    auditoria.registar(db, actor=actor, accao="DECISAO_SINISTRO", entidade="decisao", entidade_id=d.id,
                       estado_anterior=a.estado, estado_novo=estado,
                       evidencia={"apolice": a.numero, "fonte": fonte_principal, "p30": q.p30, "nivel": nivel,
                                  "taxa": taxa, "montante": montante, "qualidade": q.to_dict(),
                                  "config_versao": a.config_versao, "explicacao": explicacao})
    _notificar_decisao(db, a, d, regras)
    db.commit()
    return d, False


def _notificar_decisao(db: Session, a: Apolice, d: Decisao, regras: dict) -> None:
    normal = regras["limiares_p30_mm"]["normal_min"]
    periodo = f"entre {a.janela_inicio:%d/%m} e {a.janela_fim:%d/%m}"
    if d.estado == "PENDENTE_OPERADOR":
        semaforo, titulo = "amarelo", "Estamos a confirmar os dados da chuva"
        msg = ("Os dados de chuva da sua zona ainda não estão completos ou as fontes não concordam. "
               "Um técnico vai verificar. Por agora não há decisão de pagamento.")
    elif d.estado == "SEM_INDEMNIZACAO":
        semaforo, titulo = "verde", "Choveu o suficiente na sua zona"
        msg = (f"{periodo.capitalize()} choveu {d.p30:.0f} mm, acima do mínimo de {normal} mm que o seguro considera normal. "
               "Como a chuva foi normal, este seguro não paga nesta campanha.")
    else:
        semaforo, titulo = "vermelho", f"Seca na sua zona: vai receber {kz(d.montante)}"
        msg = (f"{periodo.capitalize()} choveu só {d.p30:.0f} mm, muito menos do que o normal ({normal} mm). "
               f"O seu seguro paga {pct(d.taxa)} do valor protegido: {kz(d.montante)}. Não precisa de fazer nada; "
               "o pagamento está a ser processado.")
    notificacoes.notificar(db, utilizador_id=a.cliente_id, apolice_id=a.id, semaforo=semaforo, titulo=titulo, mensagem=msg)


def aprovar_pagamento(db: Session, d: Decisao, operador: Utilizador) -> tuple[Pagamento, bool]:
    """Pagamento simulado. Devolve (pagamento, duplicado). Nunca há dois pagamentos por apólice e janela."""
    a = db.get(Apolice, d.apolice_id)
    chave = f"{a.numero}|{a.janela_inicio.isoformat()}"
    existente = db.scalars(select(Pagamento).where(Pagamento.chave == chave)).first()
    if existente:
        auditoria.registar(db, actor=operador.username, accao="PAGAMENTO_DUPLICADO_BLOQUEADO", entidade="pagamento",
                           entidade_id=existente.referencia, estado_anterior="PAGO", estado_novo="PAGO",
                           evidencia={"chave": chave, "decisao_pedida": d.id, "decisao_paga": existente.decisao_id})
        db.commit()
        return existente, True
    if d.estado != "PAGAMENTO_PENDENTE":
        raise OperacaoInvalida(f"A decisão está em «{d.estado}»: não há pagamento a aprovar.")
    p = Pagamento(decisao_id=d.id, apolice_id=a.id, chave=chave, montante=d.montante, estado="PAGO",
                  referencia=f"PAG-{a.numero}", aprovado_por=operador.username)
    db.add(p)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        return db.scalars(select(Pagamento).where(Pagamento.chave == chave)).one(), True
    d.estado = "PAGO"
    for passo in d.passos:
        if passo["n"] == 8:
            passo.update(estado="ok", texto=f"Pendente → aprovado → pago ({p.referencia}) · notificação enviada")
    flag_modified(d, "passos")
    auditoria.registar(db, actor=operador.username, accao="PAGAMENTO_SIMULADO", entidade="pagamento",
                       entidade_id=p.referencia, estado_anterior="PAGAMENTO_PENDENTE", estado_novo="PAGO",
                       evidencia={"apolice": a.numero, "montante": p.montante, "decisao": d.id})
    notificacoes.notificar(db, utilizador_id=a.cliente_id, apolice_id=a.id, semaforo="verde",
                           titulo=f"Pagamento de {kz(p.montante)} enviado",
                           mensagem=f"Enviámos {kz(p.montante)} referentes à apólice {a.numero} (referência {p.referencia}). "
                                    "Pagamento simulado: nenhum dinheiro real foi transferido.")
    db.commit()
    return p, False


def decisao_para_dict(d: Decisao, a: Apolice | None = None) -> dict:
    return {"id": d.id, "apolice_id": d.apolice_id, "apolice": a.numero if a else None, "fonte": d.fonte,
            "p30": d.p30, "nivel": d.nivel, "taxa": d.taxa, "montante": d.montante, "estado": d.estado,
            "qualidade": d.qualidade, "passos": d.passos, "explicacao": d.explicacao,
            "config_versao": d.config_versao, "criada_em": d.criada_em.isoformat()}
