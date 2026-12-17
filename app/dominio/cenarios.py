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
