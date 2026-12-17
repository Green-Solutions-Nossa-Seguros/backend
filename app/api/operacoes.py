"""Eventos de dados, motor de sinistros, pagamentos, notificações e auditoria."""

import hmac
from datetime import date

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.apolices import obter_apolice_autorizada
from app.db import get_db
from app.modelos import Apolice, Decisao, Evento, Notificacao, RegistoAuditoria, Utilizador
from app.seguranca import _bearer, exigir_perfil, utilizador_actual
from app.servicos import auditoria, eventos, produto
from app.servicos.sinistros import OperacaoInvalida, aprovar_pagamento, decisao_para_dict, executar
from app.settings import get_settings

router = APIRouter(prefix="/api", tags=["operações"])


# ------------------------------------------------------------------ eventos (recepção de dados)

def actor_ingestao(x_api_key: str | None = Header(default=None), cred: HTTPAuthorizationCredentials | None = Depends(_bearer),
                   db: Session = Depends(get_db)) -> str:
    """Aceita um sistema externo (X-Api-Key) ou um Operador autenticado."""
    chave = get_settings().ingest_api_key
    if x_api_key and chave and hmac.compare_digest(x_api_key, chave):
        return "sistema:ingestao"
    u = utilizador_actual(cred, db)
    if u.perfil != "operador":
        raise HTTPException(403, "Operação reservada ao perfil: operador.")
    return u.username


class EventoAPI(BaseModel):
    fonte: str = Field(examples=["inamet"])
    tipo: str = Field(default="precipitacao_diaria", examples=["precipitacao_diaria", "area_agricola"])
    regiao: str = Field(examples=["huambo"])
    data: date | None = None
    valor_mm: float | None = Field(default=None, ge=0)
    latitude: float | None = None
    longitude: float | None = None
    dataset: str = ""
    chave_idempotencia: str | None = None
    dados: dict = Field(default_factory=dict, description="GGPEN: polígono da exploração, NDVI, etc.")


@router.post("/eventos")
def receber_evento(ev: EventoAPI, db: Session = Depends(get_db), actor: str = Depends(actor_ingestao)) -> dict:
    """Serviço de recepção de dados (INAMET, GGPEN, CHIRPS, ERA5, NASA POWER). Idempotente."""
    try:
        r = eventos.receber(db, eventos.PedidoEvento(**ev.model_dump()), actor, produto.config_activa(db).conteudo)
    except eventos.EventoInvalido as e:
        db.rollback()
        raise HTTPException(422, str(e)) from None
    db.commit()
    return r.__dict__


@router.get("/eventos")
def listar_eventos(limite: int = Query(100, le=1000), db: Session = Depends(get_db),
                   _: Utilizador = Depends(exigir_perfil("operador", "gestor"))) -> list[dict]:
    return [{"id": e.id, "fonte": e.fonte, "tipo": e.tipo, "estado": e.estado, "payload": e.payload,
             "recebido_em": e.recebido_em.isoformat(), "recebido_por": e.recebido_por}
            for e in db.scalars(select(Evento).order_by(Evento.id.desc()).limit(limite))]


# ------------------------------------------------------------------ motor de sinistros

class PedidoExecucao(BaseModel):
    apolice: str = Field(description="Número (AGR-2026-0001) ou id da apólice")
    cenario: str | None = Field(default=None, examples=["normal", "seca_severa", "dados_insuficientes", "conflito_fontes"])
    fonte_principal: str | None = None
    fonte_confirmacao: str | None = None


@router.post("/sinistros/executar")
def executar_sinistro(p: PedidoExecucao, db: Session = Depends(get_db),
                      u: Utilizador = Depends(exigir_perfil("operador", "gestor"))) -> dict:
    """Corre os 8 passos para a apólice. Com «cenario», as leituras controladas entram pelo serviço de eventos."""
    a = obter_apolice_autorizada(db, p.apolice, u)
    try:
        d, duplicada = executar(db, a, u.username, cenario=p.cenario, fonte_principal=p.fonte_principal,
                                fonte_confirmacao=p.fonte_confirmacao)
    except OperacaoInvalida as e:
        db.rollback()
        raise HTTPException(422, str(e)) from None
    return {"duplicada": duplicada, **decisao_para_dict(d, a)}


@router.get("/decisoes")
def listar_decisoes(estado: str | None = None, db: Session = Depends(get_db),
                    u: Utilizador = Depends(utilizador_actual)) -> list[dict]:
    q = select(Decisao, Apolice).join(Apolice, Apolice.id == Decisao.apolice_id).order_by(Decisao.id.desc())
    if estado:
        q = q.where(Decisao.estado == estado)
    if u.perfil == "cliente":
        q = q.where(Apolice.cliente_id == u.id)
    return [decisao_para_dict(d, a) for d, a in db.execute(q)]


@router.post("/pagamentos/{decisao_id}/aprovar")
def aprovar(decisao_id: int, db: Session = Depends(get_db), u: Utilizador = Depends(exigir_perfil("operador"))) -> dict:
    d = db.get(Decisao, decisao_id)
    if d is None:
        raise HTTPException(404, "Decisão não encontrada.")
    try:
        p, duplicado = aprovar_pagamento(db, d, u)
    except OperacaoInvalida as e:
        raise HTTPException(422, str(e)) from None
    return {"duplicado": duplicado, "referencia": p.referencia, "montante": p.montante, "estado": p.estado,
            "pago_em": p.pago_em.isoformat(), "aviso": "Pagamento simulado; nenhum pagamento real foi efectuado."}


# ------------------------------------------------------------------ notificações e auditoria

@router.get("/notificacoes")
def minhas_notificacoes(db: Session = Depends(get_db), u: Utilizador = Depends(utilizador_actual)) -> list[dict]:
    return [{"id": n.id, "apolice_id": n.apolice_id, "semaforo": n.semaforo, "titulo": n.titulo, "mensagem": n.mensagem,
             "lida": n.lida, "criada_em": n.criada_em.isoformat()}
            for n in db.scalars(select(Notificacao).where(Notificacao.utilizador_id == u.id).order_by(Notificacao.id.desc()))]


@router.get("/auditoria")
def ler_auditoria(entidade: str | None = None, accao: str | None = None, limite: int = Query(200, le=2000),
                  db: Session = Depends(get_db), _: Utilizador = Depends(exigir_perfil("gestor", "operador"))) -> list[dict]:
    q = select(RegistoAuditoria).order_by(RegistoAuditoria.id.desc()).limit(limite)
    if entidade:
        q = q.where(RegistoAuditoria.entidade == entidade)
    if accao:
        q = q.where(RegistoAuditoria.accao == accao)
    return [{"id": r.id, "momento": r.momento, "actor": r.actor, "accao": r.accao, "entidade": r.entidade,
             "entidade_id": r.entidade_id, "estado_anterior": r.estado_anterior, "estado_novo": r.estado_novo,
             "evidencia": r.evidencia, "hash_anterior": r.hash_anterior, "hash": r.hash} for r in db.scalars(q)]


@router.get("/auditoria/verificar")
def verificar(db: Session = Depends(get_db), _: Utilizador = Depends(exigir_perfil("gestor", "operador"))) -> dict:
    return auditoria.verificar_cadeia(db)
