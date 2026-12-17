"""Simulação, subscrição e emissão da apólice."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import agora
from app.dominio.formatacao import kz
from app.dominio.regras import RegraInvalida, calcular_premio, janela_cobertura
from app.modelos import Apolice, Utilizador
from app.servicos import auditoria, notificacoes, produto
from app.settings import get_settings


class SubscricaoRecusada(Exception):
    def __init__(self, motivo: str):
        super().__init__(motivo)
        self.motivo = motivo


@dataclass
class PedidoSimulacao:
    regiao: str
    fase: str
    data_sementeira: date
    capital: float
    area_ha: float
    risco: str
    cultura: str = "Milho"


def data_referencia() -> date:
    """Data usada para validar a adesão. DATA_REFERENCIA fixa a data em demonstração."""
    fixa = get_settings().data_referencia
    return fixa or agora().date()


def simular(config: dict, versao: int, p: PedidoSimulacao) -> dict:
    """Aplica as regras sem guardar nada. Levanta SubscricaoRecusada se o pedido não é elegível."""
    if p.regiao not in config["regioes"]:
        raise SubscricaoRecusada(f"Local fora da cobertura do produto: «{p.regiao}». Regiões cobertas: "
                                 + ", ".join(r["nome"] for r in config["regioes"].values()) + ".")
    if p.cultura != config["cultura"]:
        raise SubscricaoRecusada(f"Cultura não coberta: «{p.cultura}». Este produto cobre apenas {config['cultura']}.")
    if p.risco not in config["riscos"]:
        raise SubscricaoRecusada(f"Risco não coberto: «{p.risco}».")
    if not p.area_ha > 0:
        raise SubscricaoRecusada("Indique uma área superior a zero.")
    try:
        inicio, fim = janela_cobertura(p.data_sementeira, p.fase, config)
        premio = calcular_premio(p.capital, config)
    except RegraInvalida as e:
        raise SubscricaoRecusada(str(e)) from None
    hoje = data_referencia()
    # TODO: aplicar config["subscricao"]["dias_minimos_antes_da_janela"] quando estiver definido.
    if hoje >= inicio:
        raise SubscricaoRecusada(
            f"Adesão fora de prazo: a janela de observação começou a {inicio:%d/%m/%Y} e a adesão foi pedida a "
            f"{hoje:%d/%m/%Y}. A adesão tem de ser feita antes do início da janela."
        )
    regiao = config["regioes"][p.regiao]
    return {
        "elegivel": True,
        "regiao": {"id": p.regiao, **regiao},
        "cultura": p.cultura,
        "fase": p.fase,
        "risco": p.risco,
        "data_sementeira": p.data_sementeira.isoformat(),
        "janela": {"inicio": inicio.isoformat(), "fim": fim.isoformat(), "dias": (fim - inicio).days + 1},
        "indicador": config["indicador"],
        "limiares_p30_mm": config["limiares_p30_mm"],
        "taxas_indemnizacao": config["taxas_indemnizacao"],
        "premio": premio.to_dict(),
        "produto": {"id": config["id"], "versao": versao, "estado": config.get("estado")},
        "aviso": "Apólice de demonstração, sem valor contratual.",
    }


def _proximo_numero(db: Session, ano: int) -> str:
    prefixo = f"AGR-{ano}-"
    total = db.scalar(select(func.count()).select_from(Apolice).where(Apolice.numero.like(f"{prefixo}%"))) or 0
    return f"{prefixo}{total + 1:04d}"


def emitir(db: Session, cliente: Utilizador, p: PedidoSimulacao) -> Apolice:
    cfg = produto.config_activa(db)
    try:
        s = simular(cfg.conteudo, cfg.versao, p)
    except SubscricaoRecusada as e:
        auditoria.registar(db, actor=cliente.username, accao="SUBSCRICAO_RECUSADA", entidade="apolice", entidade_id="-",
                           estado_novo="RECUSADA", evidencia={"motivo": e.motivo, "pedido": {**p.__dict__, "data_sementeira": p.data_sementeira.isoformat()}})
        notificacoes.notificar(db, utilizador_id=cliente.id, apolice_id=None, semaforo="vermelho",
                               titulo="Pedido de seguro não aceite", mensagem=e.motivo)
        db.commit()
        raise
    a = Apolice(
        numero=_proximo_numero(db, data_referencia().year),
        cliente_id=cliente.id,
        agricultor_nome=cliente.nome,
        regiao=p.regiao,
        latitude=s["regiao"]["latitude"],
        longitude=s["regiao"]["longitude"],
        cultura=p.cultura,
        area_ha=p.area_ha,
        fase=p.fase,
        risco=p.risco,
        data_sementeira=p.data_sementeira,
        janela_inicio=date.fromisoformat(s["janela"]["inicio"]),
        janela_fim=date.fromisoformat(s["janela"]["fim"]),
        capital=float(p.capital),
        premio=s["premio"]["premio"],
        premio_detalhe=s["premio"],
        limiares=s["limiares_p30_mm"],
        taxas=s["taxas_indemnizacao"],
        produto_id=cfg.produto_id,
        config_versao=cfg.versao,
        estado="EMITIDA",
    )
    db.add(a)
    db.flush()
    auditoria.registar(db, actor=cliente.username, accao="APOLICE_EMITIDA", entidade="apolice", entidade_id=a.numero,
                       estado_anterior=None, estado_novo="EMITIDA",
                       evidencia={"capital": a.capital, "premio": a.premio, "janela": s["janela"],
                                  "limiares": a.limiares, "config_versao": a.config_versao})
    notificacoes.notificar(
        db, utilizador_id=cliente.id, apolice_id=a.id, semaforo="verde", titulo=f"Apólice {a.numero} emitida",
        mensagem=(f"O seu milho em {s['regiao']['nome']} está protegido de {a.janela_inicio:%d/%m} a {a.janela_fim:%d/%m}. "
                  f"Se chover muito menos do que o normal nesse período, recebe até {kz(a.capital)} sem precisar de peritagem."),
    )
    db.commit()
    return a


def para_dict(a: Apolice) -> dict:
    return {
        "id": a.id, "numero": a.numero, "estado": a.estado, "agricultor": a.agricultor_nome,
        "regiao": a.regiao, "localizacao": {"latitude": a.latitude, "longitude": a.longitude},
        "cultura": a.cultura, "area_ha": a.area_ha, "fase": a.fase, "risco": a.risco,
        "data_sementeira": a.data_sementeira.isoformat(),
        "janela": {"inicio": a.janela_inicio.isoformat(), "fim": a.janela_fim.isoformat()},
        "capital": a.capital, "premio": a.premio, "premio_detalhe": a.premio_detalhe,
        "limiares_p30_mm": a.limiares, "taxas_indemnizacao": a.taxas,
        "produto": {"id": a.produto_id, "versao": a.config_versao},
        "emitida_em": a.emitida_em.isoformat(),
        "aviso": "Apólice de demonstração, sem valor contratual.",
    }
