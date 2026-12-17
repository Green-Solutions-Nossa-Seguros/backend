"""Configuração da aplicação, lida de variáveis de ambiente (ou do ficheiro .env)."""

from datetime import date
from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "sqlite:///./data/agritech.db"
    jwt_secret: str = Field(default="", repr=False)
    jwt_expires_minutes: int = 480
    cors_origins: str = "http://localhost:5173"
    demo_password_cliente: str = Field(default="", repr=False)
    demo_password_gestor: str = Field(default="", repr=False)
    demo_password_operador: str = Field(default="", repr=False)
    product_config_path: str = "config/produto.json"
    # Chave para sistemas externos (INAMET, GGPEN, recolha CHIRPS/ERA5) enviarem eventos sem login.
    ingest_api_key: str = Field(default="", repr=False)
    # Só para demonstração: fixa a "data de hoje" usada na validação da adesão (AAAA-MM-DD).
    data_referencia: date | None = None

    @field_validator("data_referencia", mode="before")
    @classmethod
    def _vazio_e_nenhum(cls, valor):
        return None if valor in ("", None) else valor

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
