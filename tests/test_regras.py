import json
from datetime import date
from pathlib import Path

import pytest

from app.dominio.cenarios import PADRAO_NORMAL, PADRAO_SECA_SEVERA
from app.dominio.qualidade import validar_observacoes
from app.dominio.regras import RegraInvalida, calcular_indemnizacao, calcular_premio, janela_cobertura

CONFIG = json.loads(Path("config/produto.json").read_text(encoding="utf-8"))


def test_premio_igual_ao_prototipo():
    p = calcular_premio(500_000, CONFIG)
    assert p.premio_puro == pytest.approx(35_500)
    assert p.premio == pytest.approx(47_925)
    assert "carregamento 35%" in p.explicacao


def test_premio_capital_invalido():
    with pytest.raises(RegraInvalida):
        calcular_premio(0, CONFIG)


def test_cenario_a_sem_activacao():
    q = validar_observacoes(PADRAO_NORMAL, CONFIG)
    assert q.aprovado and q.p30 == 114
    i = calcular_indemnizacao(500_000, q.p30, CONFIG)
    assert not i.activada and i.montante == 0 and i.nivel == "normal"
    assert "sem activação" in i.decisao


def test_cenario_b_seca_severa():
    q = validar_observacoes(PADRAO_SECA_SEVERA, CONFIG)
    assert q.aprovado and q.p30 == 46
    i = calcular_indemnizacao(500_000, q.p30, CONFIG)
    assert i.activada and i.nivel == "severo" and i.taxa == 0.5 and i.montante == 250_000
    assert i.decisao == "P30 = 46 mm, abaixo do limiar Moderado (60 mm) e não abaixo do Severo (35 mm) → nível Severo → 50% × 500 000 Kz = 250 000 Kz."


@pytest.mark.parametrize("p30,nivel,taxa", [(90, "normal", 0), (89.9, "moderado", 0.25), (60, "moderado", 0.25), (59, "severo", 0.5), (35, "severo", 0.5), (34.9, "extremo", 1)])
def test_limites_dos_niveis(p30, nivel, taxa):
    i = calcular_indemnizacao(100_000, p30, CONFIG)
    assert (i.nivel, i.taxa) == (nivel, taxa)


def test_janela_floracao_tem_30_dias():
    inicio, fim = janela_cobertura(date(2026, 10, 20), "Floração", CONFIG)
    assert inicio == date(2026, 12, 19) and fim == date(2027, 1, 17)
    assert (fim - inicio).days + 1 == 30


def test_fase_sem_janela_configurada():
    with pytest.raises(RegraInvalida):
        janela_cobertura(date(2026, 10, 20), "Enchimento do grão", CONFIG)


def test_dados_insuficientes_bloqueiam():
    q = validar_observacoes(PADRAO_SECA_SEVERA[:25], CONFIG)
    assert not q.aprovado and "Completude 83%" in q.motivos[0]


def test_conflito_entre_fontes_bloqueia():
    q = validar_observacoes(PADRAO_SECA_SEVERA, CONFIG, p30_comparacao=70)
    assert not q.aprovado and "Diferença entre fontes 34%" in q.motivos[0]
