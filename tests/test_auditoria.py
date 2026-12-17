import pytest
from sqlalchemy import text
from sqlalchemy.exc import DatabaseError

from app.db import SessionLocal
from app.servicos import auditoria


def test_cadeia_integra_e_encadeada():
    with SessionLocal() as db:
        a = auditoria.registar(db, actor="teste", accao="A", entidade="x", entidade_id=1)
        b = auditoria.registar(db, actor="teste", accao="B", entidade="x", entidade_id=1, evidencia={"v": 1})
        db.commit()
        assert b.hash_anterior == a.hash
        assert auditoria.verificar_cadeia(db)["integra"]


@pytest.mark.parametrize("sql", ["UPDATE auditoria SET actor='intruso'", "DELETE FROM auditoria"])
def test_auditoria_nao_aceita_alteracoes(sql):
    with SessionLocal() as db:
        with pytest.raises(DatabaseError):
            db.execute(text(sql))
        db.rollback()


def test_configuracao_inicial_carregada():
    from app.servicos.produto import config_versao
    with SessionLocal() as db:
        c = config_versao(db, 1)
        assert c.criado_por == "sistema" and c.conteudo["limiares_p30_mm"]["severo_min"] == 35
