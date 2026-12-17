"""Cálculo do prémio, da janela, do nível de severidade e da indemnização.

Os valores vêm sempre da configuração do produto (config/produto.json ou versão guardada),
nunca de constantes no código. Fórmulas iguais às do protótipo (src/domain.js).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date, timedelta

from app.dominio.formatacao import kz, pct


class RegraInvalida(ValueError):
    """A configuração ou o pedido não permitem aplicar a regra."""


# ---------------------------------------------------------------- prémio

@dataclass
class Premio:
    capital: float
    taxa_historica: float
    carregamento: float
    premio_puro: float
    premio: float
    metodo: str
    explicacao: str

    def to_dict(self) -> dict:
        return asdict(self)


def calcular_premio(capital: float, config: dict) -> Premio:
    """prémio puro = capital × taxa histórica; prémio = prémio puro × (1 + carregamento)."""
    capital = float(capital)
    if not capital > 0:
        raise RegraInvalida("Indique um capital seguro superior a zero.")
    preco = config["preco"]
    taxa, carregamento = float(preco["taxa_historica"]), float(preco["carregamento"])
    premio_puro = capital * taxa
    premio = premio_puro * (1 + carregamento)
    explicacao = (
        f"Taxa histórica {taxa * 100:.1f}% × capital {kz(capital)} = perda esperada {kz(premio_puro)}; "
        f"+ carregamento {pct(carregamento)} = prémio {kz(premio)}."
    )
    return Premio(capital, taxa, carregamento, premio_puro, premio, preco.get("metodo", ""), explicacao)


# ---------------------------------------------------------------- janela

def janela_cobertura(data_sementeira: date, fase: str, config: dict) -> tuple[date, date]:
    """Janela do P30: [sementeira + início, sementeira + fim[, ou seja, fim exclusivo (30 dias)."""
    fases = config["fases"]
    if fase not in fases:
        raise RegraInvalida(f"Fase desconhecida: {fase}.")
    inicio_d, fim_d = fases[fase]["inicio_dias_apos_sementeira"], fases[fase]["fim_dias_apos_sementeira"]
    if inicio_d is None or fim_d is None:
        raise RegraInvalida(f"A janela da fase «{fase}» ainda não está configurada no produto.")
    inicio = data_sementeira + timedelta(days=int(inicio_d))
    fim = data_sementeira + timedelta(days=int(fim_d) - 1)
    return inicio, fim


# ---------------------------------------------------------------- severidade e indemnização

NOMES_NIVEL = {"normal": "Normal", "moderado": "Moderado", "severo": "Severo", "extremo": "Extremo"}


@dataclass
class Indemnizacao:
    p30: float
    capital: float
    nivel: str
    nivel_nome: str
    taxa: float
    montante: float
    activada: bool
    condicao: str
    limiar_comparado: str
    decisao: str

    def to_dict(self) -> dict:
        return asdict(self)


def nivel_por_p30(p30: float, config: dict) -> tuple[str, str, str]:
    """Devolve (nível, condição da faixa, comparação com o limiar)."""
    lim = config["limiares_p30_mm"]
    normal, moderado, severo = lim["normal_min"], lim["moderado_min"], lim["severo_min"]
    if p30 >= normal:
        return "normal", f"P30 ≥ {normal} mm", f"igual ou acima do limiar Normal ({normal} mm)"
    if p30 >= moderado:
        return "moderado", f"{moderado}–{normal - 0.1:g} mm", f"abaixo do limiar Normal ({normal} mm) e não abaixo do Moderado ({moderado} mm)"
    if p30 >= severo:
        return "severo", f"{severo}–{moderado - 0.1:g} mm", f"abaixo do limiar Moderado ({moderado} mm) e não abaixo do Severo ({severo} mm)"
    return "extremo", f"P30 < {severo} mm", f"abaixo do limiar Severo ({severo} mm)"


def calcular_indemnizacao(capital: float, p30: float, config: dict) -> Indemnizacao:
    """indemnização = taxa do nível × capital seguro."""
    capital, p30 = float(capital), float(p30)
    nivel, condicao, comparacao = nivel_por_p30(p30, config)
    taxa = float(config["taxas_indemnizacao"][nivel])
    montante = capital * taxa
    activada = taxa > 0
    if activada:
        decisao = (
            f"P30 = {p30:.0f} mm, {comparacao} → nível {NOMES_NIVEL[nivel]} → "
            f"{pct(taxa)} × {kz(capital)} = {kz(montante)}."
        )
    else:
        decisao = f"P30 = {p30:.0f} mm, {comparacao} → sem activação → indemnização 0 Kz."
    return Indemnizacao(p30, capital, nivel, NOMES_NIVEL[nivel], taxa, montante, activada, condicao, comparacao, decisao)
