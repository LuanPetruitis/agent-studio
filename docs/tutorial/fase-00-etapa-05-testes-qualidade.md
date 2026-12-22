# Fase 0 · Etapa 05 — Testes e qualidade do backend

## 1. Objetivo

Automatizar o que testamos na mão nas Etapas 03 e 04 e adicionar ferramentas que acham erros sem
executar o código.

**O que você vai aprender:** teste unitário × de integração, fixtures, dublês de teste, o que o
`ruff` e o `mypy` fazem, e como saber se um teste presta.

---

## 2. Conceitos

### 2.1 Análise estática × testes

| Ferramenta | Executa o código? | Encontra |
|---|---|---|
| **ruff check** (lint) | não | import sem uso, armadilhas comuns, sintaxe antiga |
| **ruff format** | não | nada: só padroniza o visual |
| **mypy** | não | tipos incompatíveis, uso de algo que pode ser `None` |
| **pytest** | sim | comportamento errado |

Uma não substitui a outra. O `mypy` não sabe que o `/health` deveria devolver 503.

### 2.2 A pirâmide de testes

| | Unitário | Integração |
|---|---|---|
| Usa | peças falsas | Postgres de verdade |
| Velocidade | milissegundos | mais lento |
| Prova que | a **lógica** está certa | as **peças se encaixam** |
| Neste projeto | 14 testes | 4 testes |

A pirâmide sugere muitos testes unitários na base e menos testes de integração em cima.

### 2.3 Dublês de teste (*mocks*)

Para testar "o banco caiu", não precisamos derrubar o banco: usamos uma sessão falsa que lança o
erro. O risco é o dublê não se comportar como o original, e por isso os testes de integração existem.

### 2.4 E como se testa um LLM?

Um teste comum compara com um valor exato. A resposta de um LLM **varia** a cada chamada, então essa
comparação não funciona. Os **evals** da Fase 4 resolvem isso com critérios e notas. O código em
volta do modelo continua sendo testado como aqui, com um LLM falso.

---

## 3. Passo a passo

### 3.1 Dependências de desenvolvimento

```bash
uv add --dev pytest pytest-asyncio httpx ruff mypy
```
`--dev` separa o que só serve para desenvolver. Em produção, `uv sync --no-dev` não as instala.

### 3.2 Configuração no `pyproject.toml`

**pytest**
- `asyncio_mode = "auto"`: permite escrever `async def test_...` sem decorador.
- `--strict-markers`: um marcador digitado errado vira erro.
- `markers = ["integration: ..."]`: a etiqueta dos testes que precisam do banco.

**ruff**: cada letra em `select` é um conjunto de regras. Destaque para `ASYNC`, que acusa chamadas
bloqueantes dentro de `async def`, a armadilha da Etapa 03.

**mypy**
- `strict = true`: exige tipos em tudo. É fácil num projeto novo e difícil de ligar depois.
- `init_typed = true` (plugin do Pydantic): **descobrimos a falta disto testando**. Veja a seção 4.2.

### 3.3 `tests/conftest.py`

O pytest carrega este arquivo sozinho. Nele ficam as **fixtures**: funções que preparam algo e o
entregam ao teste que pedir pelo nome.

```python
@pytest.fixture(autouse=True)
def fresh_settings():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
```
`get_settings` guarda o resultado em cache. Sem limpar, um teste herdaria a configuração do anterior.
`autouse` aplica a fixture a todos os testes.

```python
AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
```
Chama a aplicação **em memória**, sem servidor nem porta. É a vantagem do contrato ASGI. Atenção:
isso não executa o `lifespan`.

### 3.4 Testes unitários

```python
app.dependency_overrides[get_session] = lambda: session
```
Aqui a injeção de dependência se paga: trocamos a sessão real por um `AsyncMock` sem mudar a rota.
`spec=AsyncSession` faz o dublê recusar métodos que não existem no original.

```python
@pytest.mark.parametrize("error", [ConnectionRefusedError(...), TimeoutError(...), ...])
```
Um teste, vários casos. Também verificamos que o texto do erro **não vaza** na resposta pública.

Em `test_config.py`, a fixture `isolated_environment` ignora o `.env`. Senão, o resultado dependeria
da máquina de cada pessoa.

### 3.5 Testes de integração

`tests/integration/conftest.py` prepara o ambiente:

1. Cria um banco vazio com o sufixo `_test`, **separado do seu**.
2. Aplica as migrations de verdade.
3. Roda o `lifespan`, que abre um pool de conexões real.
4. Apaga o banco no fim.

O teste mais útil a longo prazo:
```python
def test_models_match_migrations(alembic_config):
    command.check(alembic_config)
```
Falha quando alguém muda um modelo e esquece a migration.

### 3.6 Ajustes nas migrations

- `script.py.mako`, o modelo usado para gerar migrations, passou a usar a sintaxe atual do Python.
- O `alembic.ini` chama o `ruff format` em cada migration nova.
- `disable_existing_loggers=False` no `env.py`: ao configurar os logs, o Alembic silenciaria os
  loggers da aplicação quando roda no mesmo processo dos testes.

---

## 4. Como testar

### 4.1 Comandos do dia a dia

```bash
docker compose up -d --wait db
cd backend
uv run ruff format .                      # formata
uv run ruff check --fix .                 # lint, corrigindo o que for seguro
uv run mypy                               # tipos
uv run pytest                             # todos: 18 passed
uv run pytest -m "not integration"        # sem banco: 14 passed
```

Úteis: `uv run pytest -k health` filtra por nome; `-x` para no primeiro erro.

### 4.2 Os testes prestam?

Um teste que nunca falha não protege nada. Estragamos o código de propósito, um defeito por vez:

| Defeito inserido | pytest | mypy |
|---|---|---|
| `/health` sempre devolve 200 | ❌ 6 falhas | não vê |
| Não tratar `OSError` | ❌ 3 falhas | não vê |
| Senha visível no `repr` | ❌ 1 falha | não vê |
| Senha visível no erro de validação | ❌ 1 falha | não vê |
| Modelo novo sem migration | ❌ 1 falha | não vê |
| Número no lugar de texto na resposta | ❌ 8 falhas | **não viu**, até ligarmos `init_typed` |

O nome dessa técnica é **teste de mutação**. A última linha achou uma falha na nossa própria
configuração, e não no código.

---

## 5. Erros comuns / armadilhas

- **Testar no banco de desenvolvimento**: um dia o teste apaga seus dados. Use sempre um banco à parte.
- **Mockar tudo**: os testes passam e o sistema não funciona. Mantenha alguns de integração.
- **Pular testes em silêncio quando o banco está fora**: dá falsa segurança. Aqui eles falham.
- **Testes que dependem da ordem**: cada um deve preparar e limpar o que usa.
- **`# type: ignore` sem motivo**: silencia também os erros futuros daquela linha.
- **Chamar o LLM real nos testes**: é lento, custa dinheiro e varia. Use um falso.
- **Perseguir 100% de cobertura**: ela mostra o que foi executado, não o que foi verificado.

---

## 6. Perguntas de entrevista

1. **Qual a diferença entre teste unitário e de integração?**
   O unitário isola uma parte com dublês e verifica a lógica. O de integração usa componentes reais e
   verifica se funcionam juntos.
2. **O que é uma fixture?**
   Uma função que prepara um recurso para os testes e o limpa depois, com escopo configurável.
3. **Como você testa um endpoint que depende do banco?**
   A lógica, trocando a dependência da sessão por um dublê; a integração, com um Postgres descartável
   e as migrations aplicadas.
4. **Como saber se seus testes são bons?**
   Introduzindo defeitos e vendo se falham (teste de mutação). Cobertura sozinha não garante.
5. **Como testar uma aplicação que usa LLM?**
   O código determinístico com um LLM falso; a qualidade das respostas com evals.

---

## 7. Para ir além

- Fixtures do pytest: https://docs.pytest.org/en/stable/how-to/fixtures.html
- Regras do ruff: https://docs.astral.sh/ruff/rules/
- Experimento: em `app/api/health.py`, na linha do `response.status_code`, troque
  `HTTP_503_SERVICE_UNAVAILABLE` por `HTTP_500_INTERNAL_SERVER_ERROR`, rode os testes e leia a falha.
- Experimento: coloque um `time.sleep(1)` dentro de `async def health` e rode `uv run ruff check .`.
  Qual regra acusa?
