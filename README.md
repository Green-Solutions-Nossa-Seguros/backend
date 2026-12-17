# NOSSA AGRITECH — Protecção Rural · Backend

Backend do seguro paramétrico agrícola (protótipo do Hackathon NOSSA | ITEL 2026).
Ciclo coberto: simulação → subscrição → emissão da apólice → monitorização do clima →
activação automática → cálculo da indemnização → pagamento simulado.

> Apólice de demonstração, sem valor contratual. Só dados fictícios ou públicos.

## Stack

- Python 3.12+ · FastAPI · SQLAlchemy 2
- Base de dados: SQLite por defeito (funciona sem internet); PostgreSQL via `DATABASE_URL`
- Testes: pytest

## Instalação

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env   # preencher JWT_SECRET e as palavras-passe de demonstração
```

## Execução

```bash
uvicorn app.main:app --reload
```

- API: http://localhost:8000/api/saude
- Documentação interactiva (OpenAPI): http://localhost:8000/docs

## Testes

```bash
python -m pytest -q
```

## Variáveis de ambiente

Ver `.env.example`. Nenhuma credencial é guardada no código.
