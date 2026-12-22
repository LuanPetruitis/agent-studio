# Fase 0 · Etapa 04 — Backend conectado ao banco (SQLAlchemy + Alembic)

## 1. Objetivo

Conectar a API ao Postgres, versionar a estrutura do banco com migrations e fazer o `/health`
dizer a verdade: "consigo atender requisições?".

**O que você vai aprender:** engine, pool e sessão; o ciclo de vida de uma aplicação FastAPI;
migrations; e como uma API deve se comportar quando o banco cai.

---

## 2. Conceitos

### 2.1 As camadas até o banco

```
sua rota → Session → Engine (pool) → asyncpg (driver) → Postgres
```

| Peça | Papel | Quantas existem |
|---|---|---|
| **asyncpg** | Fala o protocolo do Postgres | — |
| **Engine** | Dona do **pool** de conexões | uma por processo |
| **Session** | Uma "conversa" com o banco: consultas e transação | uma por requisição |

**Por que um pool?** Abrir uma conexão exige rede, autenticação e um processo novo no Postgres.
O pool guarda conexões abertas e as empresta. O padrão do SQLAlchemy é manter até 5, com mais 10
temporárias em picos.

### 2.2 ORM

O **ORM** (*Object-Relational Mapper*) mapeia tabelas para classes Python. O SQLAlchemy também
permite SQL puro, que usaremos na busca híbrida da Fase 2.

### 2.3 Migrations: o "git do banco"

O código vai para o git, mas a estrutura do banco vive dentro do banco. Sem migrations, alguém roda
um `ALTER TABLE` na mão e os ambientes ficam diferentes.

Uma **migration** é um arquivo com `upgrade()` (aplicar) e `downgrade()` (desfazer). Cada uma aponta
para a anterior, formando uma corrente. O banco guarda em que ponto está numa tabela chamada
`alembic_version`.

### 2.4 Liveness × readiness

| | Pergunta | Se falhar |
|---|---|---|
| **Liveness** | O processo está vivo? | Reiniciar o processo |
| **Readiness** | Consigo atender? | Parar de enviar tráfego |

Nosso `/health` agora é de **readiness**. Se um orquestrador o usasse como liveness, reiniciaria a
API sem parar por causa de um banco fora do ar, o que não resolve nada. Se o deploy exigir as duas
checagens, separamos em duas rotas.

---

## 3. Passo a passo

### 3.1 Dependências

```bash
uv add "sqlalchemy[asyncio]" asyncpg alembic
```

### 3.2 `app/core/config.py`

```python
database_url: PostgresDsn = Field(repr=False)
```
- `PostgresDsn` valida o formato: uma URL de MySQL é recusada na partida.
- Sem valor padrão, o campo é **obrigatório**.
- `repr=False` impede que a senha apareça se alguém imprimir as configurações.

```python
hide_input_in_errors=True
```
Sem isto, um erro de validação mostraria o valor recebido, com a senha junto, no log.

### 3.3 `app/core/database.py`

```python
return create_async_engine(
    str(settings.database_url),
    pool_pre_ping=True,
    connect_args={"timeout": 5},
)
```
- Criar a engine **não abre conexão**; isso acontece no primeiro uso.
- `pool_pre_ping` testa a conexão antes de emprestá-la. Se o banco reiniciou, a conexão velha é
  trocada em vez de causar erro para o usuário.
- `timeout` limita a espera para conectar a 5 segundos.

```python
return async_sessionmaker(engine, expire_on_commit=False)
```
Por padrão, o SQLAlchemy descarta os dados do objeto após o `commit` e os recarrega ao serem lidos.
No modo assíncrono essa recarga escondida causa erro, então a desligamos.

```python
async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.session_factory() as session:
        yield session
```
Dependência com `yield`: o que vem antes prepara o recurso e o que vem depois limpa. Ao terminar a
requisição, a sessão fecha e a conexão volta ao pool, **mesmo se a rota der erro**.

### 3.4 `app/main.py`

```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    engine = create_engine(get_settings())
    app.state.session_factory = create_session_factory(engine)
    try:
        yield
    finally:
        await engine.dispose()
```
O **lifespan** roda uma vez por processo: antes do `yield` na partida, depois do `yield` no
encerramento. É o lugar de recursos compartilhados. Na Fase 1, o cliente do LLM entra aqui também.

### 3.5 `app/api/health.py`

A rota pergunta ao banco a versão do pgvector. Uma consulta só responde duas perguntas: o banco está
acessível e a extensão está ativa?

```python
except (SQLAlchemyError, OSError) as exc:
    logger.warning("Database health check failed: %s", type(exc).__name__)
```
- Conexão recusada chega como `OSError` (erro de rede), não como erro do SQLAlchemy.
- O detalhe fica no log. A resposta pública diz apenas `unavailable`.

Quando algo falta, a rota devolve **503 Service Unavailable**. Ferramentas de monitoramento olham o
código HTTP, não o JSON.

### 3.6 `app/models/base.py`

`Base` é a classe-mãe de todas as tabelas. A `NAMING_CONVENTION` dá nomes previsíveis a chaves e
índices, porque uma migration precisa do nome exato para remover uma restrição depois.

### 3.7 Alembic

```bash
uv run alembic init -t async migrations
uv run alembic revision -m "enable pgvector extension" --rev-id 0001
```

No `migrations/env.py`, duas mudanças em relação ao gerado:
- a URL vem de `get_settings()`, a mesma fonte da API, e não do `alembic.ini`, que vai para o git;
- `target_metadata = Base.metadata` permite comparar os modelos com o banco (`--autogenerate`).

O Alembic é síncrono; `connection.run_sync(...)` faz a ponte com a conexão assíncrona.

A primeira migration:
```python
def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
```
O script do Docker (Etapa 02) já faz isso, mas só no banco local. A migration garante a extensão em
**qualquer** banco, como o do CI e o de produção.

---

## 4. Como testar

```bash
docker compose up -d --wait db
cd backend
uv sync
uv run alembic upgrade head     # aplica as migrations
uv run alembic current          # 0001 (head)
uv run python -m app
```

Em outro terminal:
```bash
curl -i localhost:8000/health
# 200 {"status":"ok","environment":"development","database":"ok","pgvector_version":"1.0.0"}
```

Derrube o banco com a API ligada:
```bash
docker compose stop db
curl -i localhost:8000/health
# 503 {"status":"unavailable",...,"database":"unavailable","pgvector_version":null}

docker compose up -d --wait db
curl -i localhost:8000/health    # 200 de novo, sem reiniciar a API
```

Para ver o SQL sem executar: `uv run alembic upgrade head --sql`.

Resultados obtidos neste projeto:

| Cenário | HTTP | `database` | `pgvector_version` |
|---|---|---|---|
| Tudo certo | 200 | ok | 1.0.0 |
| Banco sem a extensão | 503 | ok | null |
| Banco parado | 503 | unavailable | null |
| Banco de volta | 200 | ok | 1.0.0 |

---

## 5. Erros comuns / armadilhas

- **Criar uma engine por requisição**: cada uma tem o próprio pool, e o Postgres esgota as conexões.
- **Editar uma migration já aplicada em outro ambiente**: quem já rodou não roda de novo. Crie uma nova.
- **Confiar cegamente no `--autogenerate`**: ele não entende renomear coluna (vê "apagar" e "criar",
  perdendo dados). Sempre leia o arquivo gerado.
- **Modelo novo que o Alembic não enxerga**: ele precisa ser importado em `app/models/__init__.py`.
- **`Field required: database_url`**: falta o `DATABASE_URL` no `.env`.
- **Segurar a sessão durante a chamada ao LLM**: a conexão fica presa por vários segundos e o pool
  acaba. Vamos cuidar disso na Fase 1.
- **`CREATE EXTENSION` sem permissão**: alguns bancos gerenciados exigem ativar a extensão pelo painel
  ou com um usuário específico.

---

## 6. Perguntas de entrevista

1. **O que é um pool de conexões e por que usar?**
   Um conjunto de conexões abertas e reutilizáveis. Evita o custo de conectar a cada requisição e
   limita quantas conexões a aplicação usa.
2. **Qual a diferença entre engine e session no SQLAlchemy?**
   A engine é única por processo e gerencia o pool. A session é curta, por requisição, e controla a
   transação.
3. **Por que usar migrations em vez de alterar o banco manualmente?**
   Para versionar a estrutura, reproduzi-la em qualquer ambiente e revisar mudanças como código.
4. **Qual a diferença entre liveness e readiness?**
   Liveness indica se o processo deve ser reiniciado; readiness, se ele pode receber tráfego.
5. **O que acontece com a sua API se o banco reiniciar?**
   Com `pool_pre_ping`, as conexões mortas são detectadas e trocadas, e a API volta sem reiniciar.

---

## 7. Para ir além

- SQLAlchemy assíncrono: https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html
- Tutorial do Alembic: https://alembic.sqlalchemy.org/en/latest/tutorial.html
- Experimento: ligue `echo=True` na engine e veja no terminal o SQL de cada requisição.
- Experimento: desligue o `pool_pre_ping`, reinicie o banco com a API ligada e chame o `/health`
  duas vezes. O que muda na primeira chamada?
