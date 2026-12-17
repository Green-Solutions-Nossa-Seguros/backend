"""Cada sessão de testes usa uma base SQLite nova num directório temporário."""

import os
import tempfile

_dir = tempfile.mkdtemp(prefix="agritech-testes-")
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{_dir}/testes.db"
os.environ["JWT_SECRET"] = "segredo-so-para-testes-" + "x" * 32
os.environ["DEMO_PASSWORD_CLIENTE"] = "cliente-teste"
os.environ["DEMO_PASSWORD_GESTOR"] = "gestor-teste"
os.environ["DEMO_PASSWORD_OPERADOR"] = "operador-teste"
os.environ["DATA_REFERENCIA"] = "2026-12-01"

from app.inicializacao import inicializar  # noqa: E402

inicializar()
