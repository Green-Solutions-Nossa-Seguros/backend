from fastapi.testclient import TestClient

from app.main import app


def test_saude():
    resposta = TestClient(app).get("/api/saude")
    assert resposta.status_code == 200
    assert resposta.json()["estado"] == "ok"
