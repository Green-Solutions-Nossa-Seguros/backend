"""Prepara a base de dados: aplica migrações e carrega a configuração inicial."""

from pathlib import Path

from alembic import command
from alembic.config import Config

from app.db import SessionLocal, engine
from app.seguranca import criar_utilizadores_demo, validar_segredo
from app.servicos import produto

RAIZ = Path(__file__).resolve().parent.parent


def migrar() -> None:
    cfg = Config(str(RAIZ / "alembic.ini"))
    cfg.set_main_option("script_location", str(RAIZ / "migrations"))
    cfg.attributes["configurar_logging"] = False
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "head")


def inicializar() -> None:
    validar_segredo()
    migrar()
    with SessionLocal() as db:
        produto.carregar_inicial(db)
        criar_utilizadores_demo(db)
        db.commit()
