from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.modelos import ConfigProduto, Utilizador
from app.seguranca import exigir_perfil
from app.servicos import produto
from app.servicos.apolices import PedidoSimulacao, SubscricaoRecusada, simular

router = APIRouter(prefix="/api", tags=["produto"])


@router.get("/config")
def ler_config(db: Session = Depends(get_db)) -> dict:
    """Regras em vigor (públicas: o cliente tem de conhecer os limites antes de aderir)."""
    c = produto.config_activa(db)
    return {"versao": c.versao, "criado_em": c.criado_em.isoformat(), "criado_por": c.criado_por, "conteudo": c.conteudo}


@router.get("/config/versoes")
def versoes(db: Session = Depends(get_db), _: Utilizador = Depends(exigir_perfil("gestor", "operador"))) -> list[dict]:
    return [{"versao": c.versao, "motivo": c.motivo, "criado_por": c.criado_por, "criado_em": c.criado_em.isoformat()}
            for c in db.scalars(select(ConfigProduto).order_by(ConfigProduto.versao.desc()))]


class PedidoConfig(BaseModel):
    conteudo: dict
    motivo: str = Field(min_length=3)


def _validar_config(c: dict) -> list[str]:
    erros = []
    try:
        lim, tx, preco = c["limiares_p30_mm"], c["taxas_indemnizacao"], c["preco"]
        if not lim["normal_min"] > lim["moderado_min"] > lim["severo_min"] >= 0:
            erros.append("Os limiares têm de respeitar normal > moderado > severo ≥ 0.")
        taxas = [tx["normal"], tx["moderado"], tx["severo"], tx["extremo"]]
        if any(not 0 <= t <= 1 for t in taxas) or taxas != sorted(taxas):
            erros.append("As taxas de indemnização têm de estar entre 0 e 1 e crescer com a severidade.")
        if preco["carregamento"] < 0 or not 0 <= preco["taxa_historica"] <= 1:
            erros.append("Carregamento tem de ser ≥ 0 e a taxa histórica entre 0 e 1.")
        q = c["qualidade_dados"]
        if not 0 < q["completude_minima_pct"] <= 100 or q["diferenca_maxima_fontes_pct"] < 0:
            erros.append("Regras de qualidade de dados inválidas.")
        for chave in ("fases", "regioes", "cultura", "riscos", "indicador"):
            c[chave]
    except (KeyError, TypeError) as e:
        erros.append(f"Campo em falta ou inválido: {e}.")
    return erros


@router.put("/config")
def alterar_config(pedido: PedidoConfig, db: Session = Depends(get_db),
                   gestor: Utilizador = Depends(exigir_perfil("gestor"))) -> dict:
    """Cria uma nova versão das regras. Apólices já emitidas mantêm a versão com que foram emitidas."""
    erros = _validar_config(pedido.conteudo)
    if erros:
        raise HTTPException(422, {"erros": erros})
    c = produto.nova_versao(db, pedido.conteudo, pedido.motivo, gestor.username)
    db.commit()
    return {"versao": c.versao, "conteudo": c.conteudo}


class PedidoSimulacaoAPI(BaseModel):
    regiao: str = "huambo"
    cultura: str = "Milho"
    fase: str = "Floração"
    data_sementeira: date
    capital: float = Field(gt=0)
    area_ha: float = Field(gt=0)
    risco: str = "Seca"

    def para_dominio(self) -> PedidoSimulacao:
        return PedidoSimulacao(**self.model_dump())


@router.post("/simulacao")
def simulacao(pedido: PedidoSimulacaoAPI, db: Session = Depends(get_db)) -> dict:
    """Simulação pública: prémio explicado, janela e limiares. Não guarda dados."""
    c = produto.config_activa(db)
    try:
        return simular(c.conteudo, c.versao, pedido.para_dominio())
    except SubscricaoRecusada as e:
        return {"elegivel": False, "motivo": e.motivo}
