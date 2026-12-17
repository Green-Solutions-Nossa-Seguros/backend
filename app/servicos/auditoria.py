"""Auditoria só de acrescentar com cadeia de hashes SHA-256.

hash = SHA-256(hash_anterior | JSON canónico do registo). Alterar ou apagar uma linha
quebra a cadeia, e verificar_cadeia() indica onde.
"""

from __future__ import annotations

import hashlib
import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import agora
from app.modelos import RegistoAuditoria

GENESIS = "0" * 64


def _conteudo(r: RegistoAuditoria) -> str:
    dados = {
        "momento": r.momento,
        "actor": r.actor,
        "accao": r.accao,
        "entidade": r.entidade,
        "entidade_id": r.entidade_id,
        "estado_anterior": r.estado_anterior,
        "estado_novo": r.estado_novo,
        "evidencia": r.evidencia,
    }
    return json.dumps(dados, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)


def _calcular_hash(hash_anterior: str, r: RegistoAuditoria) -> str:
    return hashlib.sha256(f"{hash_anterior}|{_conteudo(r)}".encode("utf-8")).hexdigest()


def registar(
    db: Session,
    *,
    actor: str,
    accao: str,
    entidade: str,
    entidade_id: str | int,
    estado_anterior: str | None = None,
    estado_novo: str | None = None,
    evidencia: dict | None = None,
) -> RegistoAuditoria:
    """Acrescenta um registo na mesma transacção da operação auditada (não faz commit)."""
    ultimo = db.scalars(select(RegistoAuditoria).order_by(RegistoAuditoria.id.desc()).limit(1).with_for_update()).first()
    r = RegistoAuditoria(
        momento=agora().isoformat(timespec="microseconds"),
        actor=actor,
        accao=accao,
        entidade=entidade,
        entidade_id=str(entidade_id),
        estado_anterior=estado_anterior,
        estado_novo=estado_novo,
        evidencia=evidencia or {},
        hash_anterior=ultimo.hash if ultimo else GENESIS,
    )
    r.hash = _calcular_hash(r.hash_anterior, r)
    db.add(r)
    db.flush()
    return r


def verificar_cadeia(db: Session) -> dict:
    anterior = GENESIS
    total = 0
    for r in db.scalars(select(RegistoAuditoria).order_by(RegistoAuditoria.id)):
        total += 1
        if r.hash_anterior != anterior or _calcular_hash(anterior, r) != r.hash:
            return {"integra": False, "registos": total, "quebra_no_registo": r.id}
        anterior = r.hash
    return {"integra": True, "registos": total, "ultimo_hash": anterior}
