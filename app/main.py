"""Ponto de entrada da API NOSSA AGRITECH — Protecção Rural."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import apolices, auth, operacoes, produto
from app.inicializacao import inicializar
from app.settings import get_settings

VERSION = "0.1.0"


@asynccontextmanager
async def ciclo_de_vida(_: FastAPI):
    inicializar()  # migrações + configuração inicial do produto
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        lifespan=ciclo_de_vida,
        title="NOSSA AGRITECH — Protecção Rural (API)",
        version=VERSION,
        description="Backend do seguro paramétrico agrícola (protótipo do Hackathon NOSSA | ITEL 2026). "
        "Apólice de demonstração, sem valor contratual.",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.get("/api/saude", tags=["sistema"])
    def saude() -> dict:
        return {"estado": "ok", "versao": VERSION}

    app.include_router(auth.router)
    app.include_router(produto.router)
    app.include_router(apolices.router)
    app.include_router(operacoes.router)
    return app


app = create_app()
