"""Autenticação (palavra-passe com scrypt + token JWT HS256) e controlo de perfis."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from datetime import timedelta

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import agora, get_db
from app.modelos import Utilizador
from app.settings import get_settings

PERFIS = ("cliente", "gestor", "operador")
_SCRYPT = {"n": 2**14, "r": 8, "p": 1, "dklen": 32}

# Utilizadores fictícios de demonstração. As palavras-passe vêm de variáveis de ambiente.
UTILIZADORES_DEMO = [
    ("cliente.demo", "Agricultor de Demonstração", "cliente", "demo_password_cliente"),
    ("gestor.demo", "Gestor NOSSA (demo)", "gestor", "demo_password_gestor"),
    ("operador.demo", "Operador (demo)", "operador", "demo_password_operador"),
]


def hash_senha(senha: str) -> str:
    sal = secrets.token_bytes(16)
    dk = hashlib.scrypt(senha.encode(), salt=sal, **_SCRYPT)
    return "scrypt$" + base64.b64encode(sal).decode() + "$" + base64.b64encode(dk).decode()


def verificar_senha(senha: str, guardado: str) -> bool:
    try:
        _, sal_b64, dk_b64 = guardado.split("$")
        dk = hashlib.scrypt(senha.encode(), salt=base64.b64decode(sal_b64), **_SCRYPT)
        return hmac.compare_digest(dk, base64.b64decode(dk_b64))
    except (ValueError, TypeError):
        return False


def validar_segredo() -> None:
    if len(get_settings().jwt_secret) < 32:
        raise RuntimeError("JWT_SECRET em falta ou com menos de 32 caracteres. Ver .env.example.")


def criar_token(u: Utilizador) -> str:
    s = get_settings()
    momento = agora()
    payload = {"sub": str(u.id), "perfil": u.perfil, "iat": momento, "exp": momento + timedelta(minutes=s.jwt_expires_minutes)}
    return jwt.encode(payload, s.jwt_secret, algorithm="HS256")


def criar_utilizadores_demo(db: Session) -> None:
    s = get_settings()
    for username, nome, perfil, campo in UTILIZADORES_DEMO:
        senha = getattr(s, campo)
        if not senha:
            continue
        u = db.scalars(select(Utilizador).where(Utilizador.username == username)).first()
        if u is None:
            db.add(Utilizador(username=username, nome=nome, perfil=perfil, senha_hash=hash_senha(senha)))
        elif not verificar_senha(senha, u.senha_hash):
            u.senha_hash = hash_senha(senha)


_bearer = HTTPBearer(auto_error=False)


def utilizador_actual(cred: HTTPAuthorizationCredentials | None = Depends(_bearer), db: Session = Depends(get_db)) -> Utilizador:
    erro = HTTPException(status.HTTP_401_UNAUTHORIZED, "Sessão inválida ou expirada.", headers={"WWW-Authenticate": "Bearer"})
    if cred is None:
        raise erro
    try:
        payload = jwt.decode(cred.credentials, get_settings().jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise erro from None
    u = db.get(Utilizador, int(payload["sub"]))
    if u is None:
        raise erro
    return u


def exigir_perfil(*perfis: str):
    def _verificar(u: Utilizador = Depends(utilizador_actual)) -> Utilizador:
        if u.perfil not in perfis:
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Operação reservada ao perfil: {', '.join(perfis)}.")
        return u
    return _verificar
