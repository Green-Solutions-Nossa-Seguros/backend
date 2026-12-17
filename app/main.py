"""Ponto de entrada da API NOSSA AGRITECH — Protecção Rural."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.settings import get_settings

VERSION = "0.1.0"


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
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

    return app


app = create_app()
