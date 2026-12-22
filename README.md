# Agent Studio

Plataforma no-code para criar agentes de IA que respondem em chats: você configura o prompt,
sobe documentos, cadastra APIs, testa no playground e acompanha métricas.

> Projeto de **aprendizado público em AI Engineering**: RAG, tool use, evals, segurança e
> observabilidade construídos do zero, com um tutorial para cada etapa.

- 📋 Plano completo: [PLANO.md](PLANO.md)
- 📚 Tutorial passo a passo: [docs/tutorial](docs/tutorial/README.md)
- 🧭 Decisões de arquitetura: [docs/decisoes](docs/decisoes/README.md)

## Status

| Fase | Tema | Status |
|---|---|---|
| 0 | Base (monorepo, Docker, FastAPI, Next.js, CI) | 🚧 em andamento |
| 1 | Agente simples (chat com streaming) | ⏳ |
| 2 | RAG (documentos, busca híbrida, citações) | ⏳ |
| 3 | Ferramentas (tool use, cofre de chaves) | ⏳ |
| 4 | Evals (suíte de testes, LLM-as-judge) | ⏳ |
| 5 | Segurança (prompt injection, SSRF, isolamento) | ⏳ |
| 6 | Observabilidade e custo | ⏳ |
| 7 | Assistente de prompt + widget | ⏳ |

## Stack

| Camada | Tecnologia |
|---|---|
| Frontend | Next.js, TypeScript, Tailwind, shadcn/ui |
| Backend | Python 3.12, FastAPI, SQLAlchemy, Pydantic |
| LLM | Claude (Anthropic SDK) |
| Banco | Postgres + pgvector |
| Fila | Redis + arq |
| Infra local | Docker Compose |

## Estrutura do repositório

```
agent-studio/
├── backend/        # API FastAPI: runtime do agente, RAG, ferramentas, evals
├── frontend/       # Next.js: construtor de agente, playground, chat, métricas
├── demo-apis/      # API fake usada pelos agentes de demonstração
├── infra/          # scripts de infraestrutura (init do Postgres)
├── docs/
│   ├── tutorial/   # um capítulo por etapa do projeto
│   ├── decisoes/   # ADRs (registros de decisão de arquitetura)
│   └── linkedin/   # rascunhos de posts
├── docker-compose.yml
├── .env.example    # variáveis de ambiente necessárias (copie para .env)
└── PLANO.md
```

> A pasta `demo-apis/` é criada na etapa em que ganha código.

## Como rodar

```bash
cp .env.example .env
docker compose up -d --wait db   # Postgres + pgvector em localhost:5433

cd backend
uv sync
uv run alembic upgrade head       # aplica as migrations
uv run python -m app             # API em localhost:8000 (documentação em /docs)
```

Em outro terminal, o frontend:

```bash
cd frontend
npm ci
npm run dev                      # página em http://localhost:3000
```

Verificações do backend (os testes de integração precisam do banco no ar):

```bash
cd backend
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest
```

Verificações do frontend:

```bash
cd frontend
npm run lint && npm run typecheck && npm test && npm run build
```

Backend e frontend entram no Compose na Etapa 07 da Fase 0.

## Licença

A definir.
