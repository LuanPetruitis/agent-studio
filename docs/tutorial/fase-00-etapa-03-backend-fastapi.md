# Fase 0 · Etapa 03 — Backend FastAPI com uv e configuração tipada

## 1. Objetivo

Criar a API do Agent Studio: um projeto Python reproduzível, uma rota `/health` e uma configuração
que é **validada na partida**.

**O que você vai aprender:** o que o `uv` resolve, o que é ASGI, quando `async` ajuda (e quando
atrapalha), como o FastAPI usa o Pydantic, injeção de dependência e configuração tipada.

---

## 2. Conceitos

### 2.1 `uv` × pip × Poetry

| | pip + venv | Poetry | uv |
|---|---|---|---|
| Ambiente virtual | manual | automático | automático |
| Lockfile | não por padrão | `poetry.lock` | `uv.lock` |
| Instala o próprio Python | não | não é o foco | sim |

Dois arquivos com papéis diferentes:
- **`pyproject.toml`**: o que *queremos* (`fastapi>=0.168.4`).
- **`uv.lock`**: o que foi *resolvido*, com a versão exata de todas as dependências, inclusive as
  indiretas. Vai para o git, para que todos instalem o mesmo conjunto.

### 2.2 WSGI, ASGI e Uvicorn

O FastAPI não abre porta de rede sozinho. Quem escuta a porta é um **servidor** (Uvicorn), que
conversa com a aplicação por um padrão:

```
navegador → Uvicorn (servidor) → ASGI (contrato) → FastAPI (aplicação) → sua função
```

O **WSGI** é o padrão antigo e síncrono. O **ASGI** suporta código assíncrono e conexões longas,
como o streaming do chat na Fase 1.

### 2.3 Por que `async` importa em apps de IA

Esperar um LLM é **I/O**: o processo fica parado, aguardando a rede. Com `await`, o servidor usa
essa espera para atender outras requisições, com uma única thread.

O que o `async` **não** faz: não acelera uma chamada individual nem ajuda em trabalho pesado de CPU.

### 2.4 Pydantic: tipos que validam de verdade

O Python ignora as anotações de tipo ao executar. O Pydantic lê essas anotações e **valida e
converte** os dados. Aparece em dois lugares nesta etapa: na resposta da API e na configuração.

---

## 3. Passo a passo

### 3.1 Criação do projeto

```bash
uv init backend --bare --python 3.12 --name agent-studio-backend
cd backend
uv python pin 3.12
uv add fastapi "uvicorn[standard]" pydantic-settings
```

- `--bare` cria só o `pyproject.toml`, sem arquivos de exemplo.
- `uv python pin` grava o `.python-version`. O Mac tem o Python 3.15, mas o projeto usa o 3.12.
- `uvicorn[standard]` inclui extras como `uvloop` (event loop mais rápido) e `watchfiles` (reload).

### 3.2 Estrutura

```
backend/
├── .python-version
├── pyproject.toml
├── uv.lock
└── app/
    ├── __main__.py      # ponto de entrada: python -m app
    ├── main.py          # monta a aplicação
    ├── api/health.py    # rotas
    └── core/config.py   # configuração
```

### 3.3 `app/core/config.py`

```python
ROOT_DIR = Path(__file__).resolve().parents[3]
```
Sobe de `backend/app/core/config.py` até a raiz do repositório, onde está o `.env`. Assim o arquivo
é encontrado a partir de qualquer pasta.

```python
model_config = SettingsConfigDict(env_file=ROOT_DIR / ".env", extra="ignore", ...)
```
`extra="ignore"` é necessário porque o `.env` é compartilhado: ele tem variáveis do Postgres e do
frontend que esta classe não conhece. Sem isso, elas causariam erro.

```python
environment: Literal["development", "test", "production"] = "development"
backend_port: int = Field(default=8000, ge=1, le=65535)
```
- O campo `backend_port` lê a variável `BACKEND_PORT` (não diferencia maiúsculas).
- `Literal` só aceita os três valores listados.
- Variáveis de ambiente são sempre texto. O Pydantic converte `"8000"` em `8000`.

**Ordem de prioridade:** variável de ambiente real → `.env` → valor padrão. Em produção não existe
`.env`: a plataforma define as variáveis e o código não muda.

```python
@lru_cache
def get_settings() -> Settings:
```
Guarda o resultado da primeira chamada. O `.env` é lido uma vez por processo.

### 3.4 `app/api/health.py`

```python
class HealthResponse(BaseModel):
    status: Literal["ok"]
    environment: str
```
O contrato da resposta. O FastAPI usa este modelo para validar a saída, gerar o JSON e montar a
documentação.

```python
@router.get("/health")
async def health(settings: Annotated[Settings, Depends(get_settings)]) -> HealthResponse:
```
- `APIRouter` agrupa rotas por assunto; o `main.py` só as conecta.
- `Depends(get_settings)` é **injeção de dependência**: a função declara do que precisa e o FastAPI
  entrega. A vantagem aparece nos testes, em que trocamos a dependência por uma falsa.
- `-> HealthResponse` define o modelo de resposta.

Por enquanto isto é uma checagem de **liveness** ("o processo está vivo?"). Na Etapa 04 entra o
banco, que é uma checagem de **readiness** ("consigo atender?").

### 3.5 `app/main.py`

```python
def create_app() -> FastAPI:
    app = FastAPI(title="Agent Studio API", version="0.1.0")
    app.include_router(health.router)
    return app

app = create_app()
```
O padrão **application factory**: uma função monta o app, o que permite criar uma instância nova em
cada teste. A variável `app` é a que o Uvicorn procura em `"app.main:app"` (`módulo:variável`).

> **Atualização:** na [Etapa 06](fase-00-etapa-06-frontend-nextjs.md) a variável `app` saiu, e o
> Uvicorn passou a chamar a função direto, com `"app.main:create_app"` e `factory=True`.

### 3.6 `app/__main__.py`

Executado por `python -m app`. Lê a configuração **antes** de subir o servidor, então um valor
inválido impede a partida. O `reload` só liga em desenvolvimento.

`host="127.0.0.1"` aceita conexões só da própria máquina. Dentro de um container isso não funciona;
veremos a mudança para `0.0.0.0` na Etapa 07.

---

## 4. Como testar

```bash
cd backend
uv sync                 # instala exatamente o que está no uv.lock
uv run python -m app
```

Em outro terminal:
```bash
curl localhost:8000/health
# {"status":"ok","environment":"development"}
```

Abra http://localhost:8000/docs: a documentação interativa foi gerada a partir dos tipos.

Provoque os erros:
```bash
BACKEND_PORT=abc uv run python -m app
# backend_port: Input should be a valid integer
ENVIRONMENT=prod uv run python -m app
# environment: Input should be 'development', 'test' or 'production'
```

Os testes automatizados com `pytest` entram na Etapa 05.

---

## 5. Erros comuns / armadilhas

- **Chamada bloqueante dentro de `async def`** (`time.sleep`, `requests.get`): trava o event loop e
  o servidor inteiro para. Use bibliotecas assíncronas ou uma rota `def` comum, que o FastAPI
  executa em outra thread.
- **`ModuleNotFoundError: No module named 'app'`**: rode o comando de dentro de `backend/`.
- **Mudei o `.env` e nada aconteceu**: o `lru_cache` mantém o valor antigo, e o reload observa
  arquivos Python, não o `.env`. Reinicie o servidor.
- **Usar `pip install` no projeto**: o pacote não entra no `pyproject.toml` nem no lock. Use `uv add`.
- **Commitar o `.venv`**: ele é recriado com `uv sync` e já está no `.gitignore`.
- **Expor segredos no `/health`**: a rota costuma ser pública. Devolva só o necessário.

---

## 6. Perguntas de entrevista

1. **Qual a diferença entre `pyproject.toml` e o lockfile?**
   O primeiro declara as faixas de versão aceitas; o segundo fixa as versões exatas resolvidas,
   incluindo as dependências indiretas, para instalações reproduzíveis.
2. **O que é ASGI e como difere de WSGI?**
   Ambos são contratos entre servidor e aplicação Python. O ASGI suporta código assíncrono e
   conexões longas, como WebSockets.
3. **Quando `async` melhora a performance?**
   Quando há muita espera de I/O concorrente, como chamadas a LLMs e ao banco. Não acelera CPU.
4. **Para que serve injeção de dependência no FastAPI?**
   Para desacoplar a rota de como seus recursos são criados, reutilizar lógica e substituir
   dependências nos testes.
5. **Por que validar a configuração na partida?**
   Para falhar cedo (*fail fast*): o erro aparece no deploy, e não na requisição de um usuário.

---

## 7. Para ir além

- Concorrência e `async` na documentação do FastAPI: https://fastapi.tiangolo.com/async/
- Documentação do uv: https://docs.astral.sh/uv/
- Experimento: crie uma rota com `await asyncio.sleep(3)` e outra com `time.sleep(3)`, ambas
  `async def`. Chame cada uma em dois terminais ao mesmo tempo e compare os tempos.
- Veja http://localhost:8000/openapi.json. Na Fase 3 o agente vai **importar** esse formato para
  descobrir quais APIs pode chamar.
