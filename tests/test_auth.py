from tests.util import cabecalho, cliente_http


def test_login_dos_tres_perfis():
    for username, perfil in [("cliente.demo", "cliente"), ("gestor.demo", "gestor"), ("operador.demo", "operador")]:
        r = cliente_http.get("/api/auth/eu", headers=cabecalho(username))
        assert r.status_code == 200 and r.json()["perfil"] == perfil


def test_login_errado_e_sem_token():
    assert cliente_http.post("/api/auth/login", json={"username": "gestor.demo", "password": "errada"}).status_code == 401
    assert cliente_http.get("/api/auth/eu").status_code == 401
    assert cliente_http.get("/api/auth/eu", headers={"Authorization": "Bearer abc"}).status_code == 401
