"""Notificações ao Cliente em linguagem simples, com semáforo (verde, amarelo, vermelho)."""

from sqlalchemy.orm import Session

from app.modelos import Notificacao


def notificar(db: Session, *, utilizador_id: int, apolice_id: int | None, semaforo: str, titulo: str, mensagem: str) -> Notificacao:
    n = Notificacao(utilizador_id=utilizador_id, apolice_id=apolice_id, semaforo=semaforo, titulo=titulo, mensagem=mensagem)
    db.add(n)
    db.flush()
    return n
