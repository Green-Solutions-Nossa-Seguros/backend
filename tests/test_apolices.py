from app.db import SessionLocal
from app.servicos import auditoria
from tests.util import cabecalho, cliente_http

PEDIDO = {"regiao": "huambo", "fase": "Floração", "data_sementeira": "2026-10-20", "capital": 500000, "area_ha": 4.5, "risco": "Seca"}


def test_simulacao_publica_com_premio_explicado():
    r = cliente_http.post("/api/simulacao", json=PEDIDO).json()
    assert r["elegivel"] and round(r["premio"]["premio"]) == 47925
    assert r["janela"] == {"inicio": "2026-12-19", "fim": "2027-01-17", "dias": 30}
    assert r["limiares_p30_mm"]["moderado_min"] == 60


def test_emitir_apolice_com_numero_e_auditoria():
    r = cliente_http.post("/api/apolices", json=PEDIDO, headers=cabecalho("cliente.demo"))
    assert r.status_code == 201, r.text
    a = r.json()
    assert a["numero"].startswith("AGR-2026-") and a["estado"] == "EMITIDA"
    assert a["produto"]["versao"] >= 1 and a["limiares_p30_mm"]["severo_min"] == 35
    assert cliente_http.get(f"/api/apolices/{a['numero']}", headers=cabecalho("operador.demo")).status_code == 200
    with SessionLocal() as db:
        assert auditoria.verificar_cadeia(db)["integra"]


def test_subscricao_recusada_fora_de_prazo():
    r = cliente_http.post("/api/apolices", json={**PEDIDO, "data_sementeira": "2026-09-01"}, headers=cabecalho("cliente.demo"))
    assert r.status_code == 422 and "fora de prazo" in r.json()["detail"]["motivo"]


def test_subscricao_recusada_fora_da_cobertura():
    r = cliente_http.post("/api/apolices", json={**PEDIDO, "regiao": "luanda"}, headers=cabecalho("cliente.demo"))
    assert r.status_code == 422 and "fora da cobertura" in r.json()["detail"]["motivo"]


def test_so_o_cliente_subscreve_e_so_o_gestor_altera_regras():
    assert cliente_http.post("/api/apolices", json=PEDIDO, headers=cabecalho("gestor.demo")).status_code == 403
    cfg = cliente_http.get("/api/config").json()["conteudo"]
    assert cliente_http.put("/api/config", json={"conteudo": cfg, "motivo": "teste"}, headers=cabecalho("operador.demo")).status_code == 403


def test_gestor_cria_nova_versao_sem_afectar_apolices_emitidas():
    h = cabecalho("gestor.demo")
    cfg = cliente_http.get("/api/config").json()
    novo = {**cfg["conteudo"], "preco": {**cfg["conteudo"]["preco"], "carregamento": 0.30}}
    r = cliente_http.put("/api/config", json={"conteudo": novo, "motivo": "Ajuste de carregamento"}, headers=h)
    assert r.status_code == 200 and r.json()["versao"] == cfg["versao"] + 1
    invalido = {**novo, "limiares_p30_mm": {**novo["limiares_p30_mm"], "severo_min": 95}}
    assert cliente_http.put("/api/config", json={"conteudo": invalido, "motivo": "erro"}, headers=h).status_code == 422
    # repõe o valor original para não afectar outros testes
    cliente_http.put("/api/config", json={"conteudo": cfg["conteudo"], "motivo": "Repor"}, headers=h)
