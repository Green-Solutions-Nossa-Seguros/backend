from fastapi.testclient import TestClient

from app.main import app

cliente_http = TestClient(app)

SENHAS = {"cliente.demo": "cliente-teste", "gestor.demo": "gestor-teste", "operador.demo": "operador-teste"}


def cabecalho(username: str) -> dict:
    r = cliente_http.post("/api/auth/login", json={"username": username, "password": SENHAS[username]})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}
