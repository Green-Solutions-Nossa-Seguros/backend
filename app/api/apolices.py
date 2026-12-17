from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.produto import PedidoSimulacaoAPI
from app.db import get_db
from app.modelos import Apolice, Utilizador
from app.seguranca import exigir_perfil, utilizador_actual
from app.servicos.apolices import SubscricaoRecusada, emitir, para_dict

router = APIRouter(prefix="/api/apolices", tags=["apólices"])


@router.post("", status_code=201)
def emitir_apolice(pedido: PedidoSimulacaoAPI, db: Session = Depends(get_db),
                   cliente: Utilizador = Depends(exigir_perfil("cliente"))) -> dict:
    """Subscrição: valida a elegibilidade, emite a apólice, regista auditoria e notifica o cliente."""
    try:
        return para_dict(emitir(db, cliente, pedido.para_dominio()))
    except SubscricaoRecusada as e:
        raise HTTPException(422, {"estado": "RECUSADA", "motivo": e.motivo}) from None


def obter_apolice_autorizada(db: Session, ref: str, u: Utilizador) -> Apolice:
    a = db.scalars(select(Apolice).where(Apolice.numero == ref)).first()
    if a is None and ref.isdigit():
        a = db.get(Apolice, int(ref))
    if a is None or (u.perfil == "cliente" and a.cliente_id != u.id):
        raise HTTPException(404, "Apólice não encontrada.")
    return a


@router.get("")
def listar(db: Session = Depends(get_db), u: Utilizador = Depends(utilizador_actual)) -> list[dict]:
    q = select(Apolice).order_by(Apolice.id.desc())
    if u.perfil == "cliente":
        q = q.where(Apolice.cliente_id == u.id)
    return [para_dict(a) for a in db.scalars(q)]


@router.get("/{ref}")
def obter(ref: str, db: Session = Depends(get_db), u: Utilizador = Depends(utilizador_actual)) -> dict:
    return para_dict(obter_apolice_autorizada(db, ref, u))
