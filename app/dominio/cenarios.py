"""Conjuntos de dados controlados da apresentação (iguais aos de src/domain.js do frontend)."""

from datetime import date, timedelta

PADRAO_NORMAL = [3, 0, 4, 7, 2, 0, 5, 8, 1, 3, 6, 0, 4, 9, 2, 5, 0, 7, 4, 2, 6, 1, 8, 3, 5, 0, 7, 4, 2, 6]  # P30 = 114 mm
PADRAO_SECA_SEVERA = [1, 0, 3, 0, 4, 2, 0, 3, 1, 0, 4, 0, 2, 3, 0, 1, 4, 0, 3, 1, 0, 3, 1, 0, 4, 2, 0, 3, 1, 0]  # P30 = 46 mm

CENARIOS = {
    "normal": {"nome": "Cenário A — Condições normais", "valores": PADRAO_NORMAL},
    "seca_severa": {"nome": "Cenário B — Seca severa", "valores": PADRAO_SECA_SEVERA},
}


def leituras_cenario(cenario: str, inicio: date) -> list[tuple[date, float]]:
    """Leituras diárias (data, mm) do cenário, alinhadas ao início da janela da apólice."""
    valores = CENARIOS[cenario]["valores"]
    return [(inicio + timedelta(days=i), float(v)) for i, v in enumerate(valores)]


# Cenários de excepção (mesmas percentagens que o protótipo mostra: completude 83%, diferença 34%)
PADRAO_DADOS_INSUFICIENTES = PADRAO_SECA_SEVERA[:25]  # 25 de 30 dias → 83%
PADRAO_CONFIRMACAO_CONFLITO = [2] * 20 + [3] * 10  # P30 = 70 mm vs 46 mm → diferença 34%

CENARIOS.update({
    "dados_insuficientes": {"nome": "Dados insuficientes", "valores": PADRAO_DADOS_INSUFICIENTES},
    "conflito_fontes": {"nome": "Conflito entre fontes", "valores": PADRAO_SECA_SEVERA,
                        "confirmacao": PADRAO_CONFIRMACAO_CONFLITO},
})


def leituras_confirmacao(cenario: str, inicio: date) -> list[tuple[date, float]]:
    valores = CENARIOS[cenario].get("confirmacao", [])
    return [(inicio + timedelta(days=i), float(v)) for i, v in enumerate(valores)]
