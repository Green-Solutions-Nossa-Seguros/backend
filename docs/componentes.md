# Componentes, licenças e serviços externos

Todos os componentes são de código aberto, com licença identificada e compatível com uso futuro pela NOSSA.

## Dependências de execução (`requirements.txt`)

| Componente | Versão | Licença | Uso |
|---|---|---|---|
| FastAPI | 0.168.1 | MIT | Framework da API |
| Uvicorn | 0.58.0 | BSD-3-Clause | Servidor HTTP |
| SQLAlchemy | 2.1.10 | MIT | Acesso à base de dados |
| Alembic | 1.20.1 | MIT | Migrações do esquema |
| pydantic-settings | 2.16.4 | MIT | Configuração por variáveis de ambiente |
| PyJWT | 2.15.1 | MIT | Tokens de sessão |
| psycopg (binary) | 3.3.10 | LGPL-3.0 | Driver PostgreSQL (biblioteca usada sem alterações) |

## Dependências de desenvolvimento (`requirements-dev.txt`)

| Componente | Versão | Licença |
|---|---|---|
| pytest | 9.2.0 | MIT |
| httpx | 0.29.0 | BSD-3-Clause |

## Bases de dados e imagens

| Componente | Licença |
|---|---|
| SQLite | Domínio público |
| PostgreSQL 16 | PostgreSQL License |
| Imagem Docker `python:3.12-slim` | PSF / licenças Debian |

## Serviços externos

Nenhum serviço externo é necessário para a demonstração: os cenários usam dados controlados guardados no código.
As fontes externas (CHIRPS, NASA POWER, ERA5, INAMET, GGPEN) entram por `POST /api/eventos`. Custos: nenhum.
