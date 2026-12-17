def kz(valor: float) -> str:
    """Formata um montante em kwanzas, como no frontend (ex.: 250 000 Kz)."""
    return f"{round(float(valor)):,}".replace(",", " ") + " Kz"


def pct(taxa: float) -> str:
    return f"{round(float(taxa) * 100)}%"
