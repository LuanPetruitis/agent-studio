# Agent Studio

[![CI](https://github.com/LuanPetruitis/agent-studio/actions/workflows/ci.yml/badge.svg)](https://github.com/LuanPetruitis/agent-studio/actions/workflows/ci.yml)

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
| 0 | Base (monorepo, Docker, FastAPI, Next.js, CI) | ✅ concluída |
| 1 | Agente simples (chat com streaming, versões, histórico de conversas) | ✅ concluída |
| 1.5 | Usuários, provedores (Claude, ChatGPT, Gemini) e chaves próprias | ✅ concluída |
| 2 | RAG (documentos, OCR, busca híbrida, citações) | ✅ concluída |
| 3 | Ferramentas (tool use) | 🚧 em andamento |
| 4 | Evals (suíte de testes, LLM-as-judge) | ⏳ |
| 5 | Segurança (prompt injection, SSRF, isolamento) | ⏳ |
| 6 | Observabilidade e custo | ⏳ |
| 7 | Assistente de prompt + widget | ⏳ |

## O que já funciona

- **Agentes:** crie, edite e arquive pela tela, escolhendo modelo, tom e instruções.
- **Playground:** converse ao lado da configuração, com a resposta chegando aos poucos e botão de parar.
- **Custo à vista:** modelo, tempo, tokens e preço de cada resposta.
- **Versões:** compare o que mudou, palavra por palavra, e restaure uma antiga.
- **Conversas:** reabra e continue qualquer conversa anterior.
- **Contas:** cada pessoa entra com e-mail e senha e só vê o que é seu.
- **Provedores:** Claude, ChatGPT ou Gemini, com a chave de cada pessoa, guardada criptografada.
- **Documentos:** envie PDF, DOCX, TXT, MD ou fotos (JPG e PNG). O agente responde com base neles e mostra de onde tirou
  cada informação. A leitura, inclusive de páginas escaneadas, e a busca rodam no seu computador. Os trechos encontrados
  vão para o provedor junto com a pergunta.

Ainda faltam limite de tentativas de login e recuperação de senha: use só na sua máquina.

## Stack

| Camada | Tecnologia |
|---|---|
| Frontend | Next.js, TypeScript, Tailwind, shadcn/ui |
| Backend | Python 3.12, FastAPI, SQLAlchemy, Pydantic |
| LLM | Claude, ChatGPT e Gemini, com os SDKs oficiais |
| Embeddings | BGE-M3, local |
| OCR | RapidOCR, local |
| Banco | Postgres + pgvector |
| Fila | O próprio Postgres, com um worker separado |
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
├── Makefile        # atalhos do dia a dia
├── .env.example    # variáveis de ambiente necessárias (copie para .env)
└── PLANO.md
```

## Como rodar

Você só precisa do Docker:

```bash
make up      # sobe banco, migrations, API e frontend (na 1ª vez, baixa um modelo de 0,6 GB)
```

Para conversar com os agentes, crie uma conta na página e cadastre em **Configurações** a sua chave
da Anthropic, da OpenAI ou do Google. Cada pessoa usa e paga a própria chave.

- Página: http://localhost:3000
- API: http://localhost:8000/docs
- API de demonstração (uma pousada fictícia): http://localhost:8200/docs
- Banco: `localhost:5433`

Os arquivos em `backend/app` e `frontend/src` recarregam sozinhos ao serem editados. O comando cria
o `.env` a partir do `.env.example` na primeira vez e gera nele a `VAULT_KEYS`, que criptografa as
chaves salvas pelos usuários: guarde uma cópia dela. Rode `make` para ver todos os atalhos.

### Verificações

Rodam na sua máquina e precisam do [uv](https://docs.astral.sh/uv/) e do Node.js:

```bash
(cd backend && uv sync) && (cd demo-apis && uv sync) && (cd frontend && npm ci)   # só na primeira vez
make check   # lint, tipos, testes e build
```

## Licença

A definir.
