from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.modelos import Utilizador
from app.seguranca import criar_token, utilizador_actual, verificar_senha
from app.servicos import auditoria

router = APIRouter(prefix="/api/auth", tags=["autenticação"])


class PedidoLogin(BaseModel):
    username: str
    password: str


@router.post("/login")
def login(pedido: PedidoLogin, db: Session = Depends(get_db)) -> dict:
    u = db.scalars(select(Utilizador).where(Utilizador.username == pedido.username)).first()
    if u is None or not verificar_senha(pedido.password, u.senha_hash):
        auditoria.registar(db, actor=pedido.username[:64], accao="LOGIN_FALHADO", entidade="utilizador",
                           entidade_id=pedido.username[:64])
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Utilizador ou palavra-passe incorrectos.")
    auditoria.registar(db, actor=u.username, accao="LOGIN", entidade="utilizador", entidade_id=u.id)
    db.commit()
    return {"token": criar_token(u), "tipo": "Bearer", "perfil": u.perfil, "nome": u.nome}


@router.get("/eu")
def eu(u: Utilizador = Depends(utilizador_actual)) -> dict:
    return {"id": u.id, "username": u.username, "nome": u.nome, "perfil": u.perfil}
