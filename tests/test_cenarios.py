"""Os 6 cenários da apresentação (secção 5 do briefing), de ponta a ponta pela API."""

from tests.test_apolices import PEDIDO
from tests.util import cabecalho, cliente_http


def nova_apolice() -> str:
    r = cliente_http.post("/api/apolices", json=PEDIDO, headers=cabecalho("cliente.demo"))
    assert r.status_code == 201, r.text
    return r.json()["numero"]


def executar(numero: str, cenario: str) -> dict:
    r = cliente_http.post("/api/sinistros/executar", json={"apolice": numero, "cenario": cenario}, headers=cabecalho("operador.demo"))
    assert r.status_code == 200, r.text
    return r.json()


def test_cenario_2_seca_severa_paga_uma_so_vez():
    numero = nova_apolice()
    d = executar(numero, "seca_severa")
    assert d["estado"] == "PAGAMENTO_PENDENTE" and d["p30"] == 46 and d["nivel"] == "severo" and d["montante"] == 250000
    assert [p["nome"] for p in d["passos"]] == ["Dados recebidos", "Validação", "Processamento", "Indicador P30",
                                              "Comparação com limiar", "Activação", "Cálculo e evidência", "Pagamento e notificação"]
    assert "cenario_seca_severa" in d["passos"][0]["texto"]
    h = cabecalho("operador.demo")
    p1 = cliente_http.post(f"/api/pagamentos/{d['id']}/aprovar", headers=h).json()
    assert p1["estado"] == "PAGO" and not p1["duplicado"]
    # cenário 5: evento duplicado → nenhuma segunda decisão nem segundo pagamento
    assert executar(numero, "seca_severa")["duplicada"] is True
    p2 = cliente_http.post(f"/api/pagamentos/{d['id']}/aprovar", headers=h).json()
    assert p2["duplicado"] is True and p2["referencia"] == p1["referencia"]
    auditoria = cliente_http.get("/api/auditoria", headers=h).json()
    accoes = {r["accao"] for r in auditoria}
    assert {"APOLICE_EMITIDA", "EVENTO_RECEBIDO", "EVENTO_DUPLICADO", "DECISAO_SINISTRO",
            "DECISAO_DUPLICADA_BLOQUEADA", "PAGAMENTO_SIMULADO", "PAGAMENTO_DUPLICADO_BLOQUEADO"} <= accoes
    assert cliente_http.get("/api/auditoria/verificar", headers=h).json()["integra"]
    notifs = cliente_http.get("/api/notificacoes", headers=cabecalho("cliente.demo")).json()
    assert any(n["semaforo"] == "vermelho" and "250 000 Kz" in n["titulo"] for n in notifs)


def test_cenario_3_condicoes_normais_sem_indemnizacao():
    d = executar(nova_apolice(), "normal")
    assert d["estado"] == "SEM_INDEMNIZACAO" and d["p30"] == 114 and d["montante"] == 0
    assert "sem activação" in d["explicacao"]
    r = cliente_http.post(f"/api/pagamentos/{d['id']}/aprovar", headers=cabecalho("operador.demo"))
    assert r.status_code == 422


def test_cenario_6_dados_insuficientes_e_conflito_ficam_pendentes():
    for cenario, motivo in [("dados_insuficientes", "Completude 83%"), ("conflito_fontes", "Diferença entre fontes 34%")]:
        d = executar(nova_apolice(), cenario)
        assert d["estado"] == "PENDENTE_OPERADOR" and d["montante"] == 0 and motivo in d["explicacao"]
        assert d["passos"][-1]["texto"] == "Pendente — Operador"


def test_cliente_nao_executa_motor_nem_ve_auditoria():
    h = cabecalho("cliente.demo")
    assert cliente_http.post("/api/sinistros/executar", json={"apolice": "1", "cenario": "normal"}, headers=h).status_code == 403
    assert cliente_http.get("/api/auditoria", headers=h).status_code == 403


def test_evento_inamet_e_correccao_cria_nova_versao():
    h = cabecalho("operador.demo")
    base = {"fonte": "inamet", "regiao": "huambo", "data": "2026-12-20", "valor_mm": 4.0, "dataset": "Estação Huambo (fictícia)"}
    r1 = cliente_http.post("/api/eventos", json=base, headers=h).json()
    r2 = cliente_http.post("/api/eventos", json=base, headers=h).json()
    r3 = cliente_http.post("/api/eventos", json={**base, "valor_mm": 5.5}, headers=h).json()
    assert r1["versao"] == 1 and r2["duplicado"] and r3["versao"] == 2 and r3["estado"] == "CORRECCAO"
    ggpen = cliente_http.post("/api/eventos", json={"fonte": "ggpen", "tipo": "area_agricola", "regiao": "huambo",
                                                     "dados": {"poligono": [[15.73, -12.77], [15.74, -12.77], [15.74, -12.78]], "ndvi": 0.41}},
                              headers=h).json()
    assert ggpen["estado"] == "REGISTADO_CONFIRMACAO" and ggpen["observacao_id"] is None
    assert cliente_http.post("/api/eventos", json={**base, "fonte": "desconhecida"}, headers=h).status_code == 422
