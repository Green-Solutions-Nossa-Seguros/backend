# NOSSA AGRITECH — Protecção Rural · Backend

Backend do seguro paramétrico agrícola (protótipo do Hackathon NOSSA | ITEL 2026).
Ciclo coberto: simulação → subscrição → emissão da apólice → recepção de dados do clima →
activação automática → cálculo da indemnização → pagamento simulado → notificação, com auditoria.

> Apólice de demonstração, sem valor contratual. Só dados fictícios ou públicos.

## Stack

- Python 3.12+ · FastAPI · SQLAlchemy 2 · Alembic
- Base de dados: **SQLite por defeito** (funciona sem internet); **PostgreSQL** via `DATABASE_URL`
- Autenticação: palavra-passe em scrypt + token JWT; perfis Cliente, Gestor e Operador
- Testes: pytest (os 6 cenários da apresentação, em SQLite e PostgreSQL)

Licenças de cada componente: [docs/componentes.md](docs/componentes.md).

## Instalação e execução (local, sem internet)

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
```

Preencher no `.env` pelo menos `JWT_SECRET` (32+ caracteres) e as três `DEMO_PASSWORD_*`. Para gerar um segredo:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

```bash
uvicorn app.main:app --reload
```

Ao arrancar, a API aplica as migrações, carrega `config/produto.json` como versão 1 das regras e cria os
utilizadores de demonstração. Documentação interactiva: http://localhost:8000/docs

### Com PostgreSQL (Docker)

Definir também `POSTGRES_PASSWORD` no `.env`:

```bash
docker compose up --build
```

## Testes

```bash
python -m pytest -q
```

Contra PostgreSQL: `TEST_DATABASE_URL=postgresql+psycopg://... python -m pytest -q` (base vazia).

## Variáveis de ambiente

| Variável | Para quê |
|---|---|
| `DATABASE_URL` | SQLite (por defeito) ou PostgreSQL |
| `JWT_SECRET` | Assina os tokens de sessão. Obrigatória, 32+ caracteres |
| `JWT_EXPIRES_MINUTES` | Validade da sessão (por defeito 480) |
| `CORS_ORIGINS` | Origens do frontend autorizadas, separadas por vírgulas |
| `DEMO_PASSWORD_CLIENTE` / `_GESTOR` / `_OPERADOR` | Palavras-passe de `cliente.demo`, `gestor.demo`, `operador.demo` |
| `INGEST_API_KEY` | Chave dos sistemas externos que enviam eventos (cabeçalho `X-Api-Key`) |
| `PRODUCT_CONFIG_PATH` | Ficheiro das regras iniciais (por defeito `config/produto.json`) |
| `DATA_REFERENCIA` | Só demonstração: fixa a "data de hoje" usada para aceitar ou recusar a adesão |
| `POSTGRES_PASSWORD` | Só docker-compose |

Nenhuma credencial está no código.

## Organização

```
config/produto.json     regras do produto (limiares, taxas, preço, janelas, qualidade, fontes, regiões)
app/dominio/            regras puras: prémio, janela, nível, indemnização, qualidade, cenários
app/servicos/           apólices, eventos (recepção de dados), sinistros, auditoria, notificações, configuração
app/api/                rotas HTTP e controlo de perfis
migrations/             esquema da base de dados (Alembic), incluindo bloqueio de UPDATE/DELETE na auditoria
tests/                  regras, auditoria, autenticação, apólices e cenários de ponta a ponta
```

## API

| Rota | Perfil | O que faz |
|---|---|---|
| `POST /api/auth/login` · `GET /api/auth/eu` | todos | Login e utilizador actual |
| `GET /api/config` | público | Regras em vigor (limiares, taxas, prémio, janelas) |
| `PUT /api/config` · `GET /api/config/versoes` | Gestor | Nova versão das regras (validada e auditada) |
| `POST /api/simulacao` | público | Prémio explicado, janela e limiares, ou motivo de recusa |
| `POST /api/apolices` | Cliente | Subscrição: emite `AGR-AAAA-NNNN` ou recusa com motivo |
| `GET /api/apolices` · `GET /api/apolices/{numero}` | todos (Cliente só as suas) | Apólices |
| `POST /api/eventos` | Operador ou `X-Api-Key` | Recepção de dados (INAMET, GGPEN, CHIRPS, ERA5, NASA POWER) |
| `GET /api/eventos` | Operador, Gestor | Eventos recebidos |
| `POST /api/sinistros/executar` | Operador, Gestor | Motor de 8 passos (com `cenario` opcional) |
| `GET /api/decisoes` | todos (Cliente só as suas) | Decisões; `?estado=PENDENTE_OPERADOR` para a fila do Operador |
| `POST /api/pagamentos/{decisao}/aprovar` | Operador | Pagamento simulado (nunca dois por apólice e janela) |
| `GET /api/notificacoes` | todos | Caixa de entrada do utilizador |
| `GET /api/auditoria` · `GET /api/auditoria/verificar` | Gestor, Operador | Registo e verificação da cadeia de hashes |

## Cenários da apresentação

Cenários de `POST /api/sinistros/executar`: `normal` (A, P30 = 114 mm, sem indemnização),
`seca_severa` (B, P30 = 46 mm, Severo, 50%), `dados_insuficientes` (completude 83%) e
`conflito_fontes` (diferença 34%). As leituras entram pelo mesmo serviço de eventos que as fontes reais.

## Decisões em aberto (TODO)

- Janelas do P30 das fases "Crescimento vegetativo" e "Enchimento do grão".
- Data limite de adesão: hoje recusa-se só quando a janela já começou.
- Prémio: taxa histórica fixa de 7,1% (como no protótipo); falta o cálculo sobre a série CHIRPS.
