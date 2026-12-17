"""Serviço de recepção de dados: todas as fontes entram pelo mesmo caminho.

- precipitacao_diaria: leitura diária (INAMET, CHIRPS, ERA5, NASA POWER, cenário). Guarda valor, data,
  localização, fonte e versão. Uma correcção do mesmo dia cria nova versão; nada é apagado.
- area_agricola (GGPEN): localiza e confirma a exploração; nunca decide o pagamento sozinha.
O mesmo evento recebido duas vezes (mesma chave de idempotência) é registado como duplicado e ignorado.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modelos import Evento, Observacao
from app.servicos import auditoria

FONTES = {
    "inamet": "INAMET",
    "ggpen": "GGPEN",
    "chirps": "CHIRPS v2",
    "era5": "ERA5",
    "nasa_power": "NASA POWER",
}
TIPOS = ("precipitacao_diaria", "area_agricola")


class EventoInvalido(ValueError):
    pass


@dataclass
class PedidoEvento:
    fonte: str
    tipo: str
    regiao: str
    latitude: float | None = None
    longitude: float | None = None
    data: date | None = None
    valor_mm: float | None = None
    dataset: str = ""
    chave_idempotencia: str | None = None
    dados: dict = field(default_factory=dict)


@dataclass
class ResultadoEvento:
    evento_id: int
    duplicado: bool
    estado: str
    observacao_id: int | None = None
    versao: int | None = None


def fonte_valida(fonte: str) -> bool:
    return fonte in FONTES or fonte.startswith("cenario_")


def _chave(p: PedidoEvento) -> str:
    if p.chave_idempotencia:
        return p.chave_idempotencia[:160]
    base = json.dumps([p.fonte, p.tipo, p.regiao, str(p.data), p.valor_mm, p.dataset, p.dados], sort_keys=True, default=str)
    return f"{p.fonte}:{hashlib.sha256(base.encode()).hexdigest()[:40]}"


def receber(db: Session, p: PedidoEvento, actor: str, config: dict) -> ResultadoEvento:
    if not fonte_valida(p.fonte):
        raise EventoInvalido(f"Fonte desconhecida: «{p.fonte}». Fontes aceites: {', '.join(FONTES)}.")
    if p.tipo not in TIPOS:
        raise EventoInvalido(f"Tipo de evento desconhecido: «{p.tipo}».")
    if p.regiao not in config["regioes"]:
        raise EventoInvalido(f"Região fora da cobertura: «{p.regiao}».")
    if p.tipo == "precipitacao_diaria":
        if p.data is None:
            raise EventoInvalido("Leitura sem data.")
        if p.valor_mm is not None and not p.valor_mm >= 0:
            raise EventoInvalido("Precipitação negativa ou inválida.")

    chave = _chave(p)
    existente = db.scalars(select(Evento).where(Evento.chave_idempotencia == chave)).first()
    if existente:
        auditoria.registar(db, actor=actor, accao="EVENTO_DUPLICADO", entidade="evento", entidade_id=existente.id,
                           estado_anterior=existente.estado, estado_novo=existente.estado,
                           evidencia={"chave": chave, "fonte": p.fonte})
        return ResultadoEvento(existente.id, True, "DUPLICADO_IGNORADO")

    payload = {"regiao": p.regiao, "data": str(p.data) if p.data else None, "valor_mm": p.valor_mm,
               "dataset": p.dataset, "latitude": p.latitude, "longitude": p.longitude, "dados": p.dados}
    ev = Evento(chave_idempotencia=chave, fonte=p.fonte, tipo=p.tipo, payload=payload, estado="RECEBIDO", recebido_por=actor)
    db.add(ev)
    db.flush()

    obs = None
    if p.tipo == "precipitacao_diaria":
        reg = config["regioes"][p.regiao]
        ultima = db.scalar(select(func.max(Observacao.versao)).where(
            Observacao.fonte == p.fonte, Observacao.regiao == p.regiao, Observacao.data == p.data)) or 0
        obs = Observacao(regiao=p.regiao, latitude=p.latitude if p.latitude is not None else reg["latitude"],
                         longitude=p.longitude if p.longitude is not None else reg["longitude"], data=p.data,
                         valor_mm=p.valor_mm, fonte=p.fonte, dataset=p.dataset or FONTES.get(p.fonte, p.fonte),
                         versao=ultima + 1, evento_id=ev.id)
        db.add(obs)
        db.flush()
        ev.estado = "PROCESSADO" if ultima == 0 else "CORRECCAO"
    else:
        ev.estado = "REGISTADO_CONFIRMACAO"  # GGPEN: confirma a área; não entra no cálculo do P30

    auditoria.registar(db, actor=actor, accao="EVENTO_RECEBIDO", entidade="evento", entidade_id=ev.id,
                       estado_novo=ev.estado, evidencia={"fonte": p.fonte, "tipo": p.tipo, **payload,
                                                         "versao": obs.versao if obs else None})
    return ResultadoEvento(ev.id, False, ev.estado, obs.id if obs else None, obs.versao if obs else None)


def serie(db: Session, fonte: str, regiao: str, inicio: date, fim: date) -> list[Observacao]:
    """Última versão de cada dia da janela, para uma fonte e região."""
    obs = db.scalars(select(Observacao).where(
        Observacao.fonte == fonte, Observacao.regiao == regiao, Observacao.data >= inicio, Observacao.data <= fim
    ).order_by(Observacao.data, Observacao.versao)).all()
    por_dia: dict[date, Observacao] = {}
    for o in obs:
        por_dia[o.data] = o  # a versão mais alta fica por último
    return [por_dia[d] for d in sorted(por_dia)]
