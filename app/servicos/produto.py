"""Configuração do produto versionada: a versão activa é a mais recente guardada."""

from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modelos import ConfigProduto
from app.servicos import auditoria
from app.settings import get_settings


def ler_ficheiro() -> dict:
    return json.loads(Path(get_settings().product_config_path).read_text(encoding="utf-8"))


def config_activa(db: Session) -> ConfigProduto:
    c = db.scalars(select(ConfigProduto).order_by(ConfigProduto.versao.desc()).limit(1)).first()
    if c is None:
        raise RuntimeError("Configuração do produto não carregada. Execute a inicialização da base de dados.")
    return c


def config_versao(db: Session, versao: int) -> ConfigProduto | None:
    return db.scalars(select(ConfigProduto).where(ConfigProduto.versao == versao)).first()


def carregar_inicial(db: Session) -> None:
    """Na primeira execução, guarda config/produto.json como versão inicial."""
    if db.scalars(select(ConfigProduto).limit(1)).first():
        return
    conteudo = ler_ficheiro()
    c = ConfigProduto(produto_id=conteudo["id"], versao=int(conteudo.get("versao", 1)), conteudo=conteudo,
                      motivo="Carga inicial de config/produto.json", criado_por="sistema")
    db.add(c)
    db.flush()
    auditoria.registar(db, actor="sistema", accao="CONFIG_CARREGADA", entidade="config_produto",
                       entidade_id=c.versao, estado_novo="ACTIVA", evidencia={"ficheiro": get_settings().product_config_path})


def nova_versao(db: Session, conteudo: dict, motivo: str, actor: str) -> ConfigProduto:
    actual = config_activa(db)
    conteudo = {**conteudo, "id": actual.produto_id, "versao": actual.versao + 1}
    c = ConfigProduto(produto_id=actual.produto_id, versao=actual.versao + 1, conteudo=conteudo, motivo=motivo, criado_por=actor)
    db.add(c)
    db.flush()
    alteracoes = {k: {"antes": actual.conteudo.get(k), "depois": conteudo.get(k)}
                  for k in conteudo if k not in ("versao",) and conteudo.get(k) != actual.conteudo.get(k)}
    auditoria.registar(db, actor=actor, accao="CONFIG_NOVA_VERSAO", entidade="config_produto", entidade_id=c.versao,
                       estado_anterior=f"v{actual.versao}", estado_novo=f"v{c.versao}",
                       evidencia={"motivo": motivo, "alteracoes": alteracoes})
    return c
