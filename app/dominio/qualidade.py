"""Regras de qualidade dos dados: nunca pagar se a qualidade mínima não for cumprida."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field


@dataclass
class ResultadoQualidade:
    completude_pct: float
    diferenca_fontes_pct: float | None
    p30: float
    leituras_validas: int
    aprovado: bool
    motivos: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def _valido(valor) -> bool:
    try:
        v = float(valor)
    except (TypeError, ValueError):
        return False
    return math.isfinite(v) and v >= 0


def validar_observacoes(valores: list, config: dict, dias_esperados: int = 30, p30_comparacao: float | None = None) -> ResultadoQualidade:
    q = config["qualidade_dados"]
    validos = [float(v) for v in valores if _valido(v)]
    completude = len(validos) / dias_esperados * 100
    p30 = sum(validos)
    diferenca = None
    if p30_comparacao is not None and math.isfinite(p30_comparacao):
        diferenca = abs(p30 - p30_comparacao) / max(p30, p30_comparacao, 1) * 100
    motivos = []
    if completude < q["completude_minima_pct"]:
        motivos.append(f"Completude {completude:.0f}% inferior ao mínimo de {q['completude_minima_pct']}%.")
    if diferenca is not None and diferenca > q["diferenca_maxima_fontes_pct"]:
        motivos.append(f"Diferença entre fontes {diferenca:.0f}% superior ao limite de {q['diferenca_maxima_fontes_pct']}%.")
    return ResultadoQualidade(completude, diferenca, p30, len(validos), not motivos, motivos)
