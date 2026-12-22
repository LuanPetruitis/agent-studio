# Fase 0 · Etapa 07 — Tudo no Docker Compose

## 1. Objetivo

Trocar três terminais por um comando: `make up` sobe banco, migrations, API e frontend, na ordem
certa e com hot reload.

**O que você vai aprender:** como uma imagem é construída em camadas, builds multi-stage, rede entre
containers, ordem de partida e a diferença entre ambiente de desenvolvimento e de produção.

---

## 2. Conceitos

### 2.1 Camadas e cache

Cada instrução do Dockerfile gera uma **camada**. No próximo build, o Docker reaproveita as camadas
até a primeira que mudou e refaz **todas** as seguintes. Por isso a ordem importa:

```dockerfile
COPY pyproject.toml uv.lock ./   # muda raramente
RUN uv sync                      # lento, mas quase sempre em cache
COPY app ./app                   # muda toda hora
```
Se o código viesse antes, cada linha alterada reinstalaria todas as dependências.

### 2.2 Multi-stage

Um Dockerfile pode ter vários `FROM`. Uma etapa instala e compila; a final copia só o resultado.

| Imagem do frontend | Tamanho |
|---|---|
| desenvolvimento (todo o `node_modules`) | 1,9 GB |
| produção (só os arquivos usados) | 428 MB |

Menor significa deploy mais rápido e menos programas que um invasor poderia usar.

### 2.3 `localhost` dentro de um container

Cada container tem o próprio `localhost`. Para o backend, `localhost:5433` é ele mesmo, não o banco.

| Quem chama | Quem responde | Endereço |
|---|---|---|
| backend (container) | banco | `db:5432` |
| você, no terminal | banco | `localhost:5433` |
| **navegador** | backend | `localhost:8000` |

A última linha confunde muita gente: o JavaScript do frontend roda no **navegador**, fora da rede do
Compose. Ali, o nome `backend` não existe.

### 2.4 Desenvolvimento × produção

| | Desenvolvimento (Compose) | Produção (imagem `runtime`) |
|---|---|---|
| Código | montado do seu Mac | copiado para a imagem |
| Reload | sim | não |
| Next.js | `next dev` | servidor otimizado |

---

## 3. Passo a passo

### 3.1 `backend/Dockerfile`

```dockerfile
COPY --from=astral/uv:0.10.9 /uv /bin/uv
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-dev
```
- `COPY --from` pega um arquivo de outra imagem.
- `--locked` falha se o `uv.lock` estiver desatualizado. `--no-dev` deixa pytest e ruff de fora.
- `--mount=type=cache` guarda os downloads entre builds sem pôr nada na imagem.

```dockerfile
FROM python:3.12-slim AS runtime
RUN useradd --system --no-create-home app
...
USER app
```
Por padrão, containers rodam como **root**. Com um usuário comum, uma falha na API dá bem menos poder
a quem a explorar.

```dockerfile
CMD ["python", "-m", "app"]
```
Com colchetes, o Python é o processo principal e recebe o aviso de parada, encerrando as conexões com
calma. Sem colchetes, um shell ficaria no meio do caminho.

### 3.2 `BACKEND_HOST`

`127.0.0.1` aceita conexões só de dentro da própria máquina, que aqui é o container. A imagem define
`0.0.0.0` para aceitar as que vêm de fora. No seu Mac, o padrão continua fechado.

### 3.3 `frontend/Dockerfile`

Quatro etapas: `deps` (instala), `dev` (hot reload), `builder` (compila) e `runtime` (final). O
Compose escolhe a `dev` com `target: dev`.

```dockerfile
ARG NEXT_PUBLIC_API_URL=http://localhost:8000
```
`ARG` é um valor de **build**. A URL é gravada no JavaScript, então cada ambiente precisa do seu
build.

No `next.config.ts`, `output: "standalone"` faz o Next descobrir quais arquivos o servidor usa e
separar só esses.

### 3.4 `.dockerignore`

Impede que `node_modules`, `.venv` e `.env` entrem na imagem. Um segredo copiado para uma camada
continua lá **mesmo se apagado depois**.

### 3.5 `docker-compose.yml`

**Ordem de partida:**
```
db (saudável) → migrate (terminou com sucesso) → backend
```
```yaml
depends_on:
  migrate:
    condition: service_completed_successfully
```
O `migrate` aplica as migrations e encerra. Se falhar, o backend não sobe com um banco desatualizado.
Fazer isso dentro da API seria arriscado: com várias cópias, todas tentariam migrar ao mesmo tempo.

**Hot reload:**
```yaml
volumes:
  - ./backend/app:/app/app:ro
```
O container enxerga os arquivos do seu Mac. `:ro` impede que ele os altere.

**Portas só para a sua máquina:**
```yaml
ports:
  - "127.0.0.1:5433:5432"
```
Sem o `127.0.0.1`, o Docker publica a porta para toda a rede. Num Wi-Fi público, qualquer pessoa
poderia tentar entrar no banco. Era assim desde a Etapa 02, e corrigimos agora.

**Âncora do YAML:** `&backend-env` dá nome a um bloco e `*backend-env` o reutiliza.

### 3.6 `Makefile`

```makefile
up: .env ## Build and start everything
	docker compose up --build --detach --wait
```
- `up` é o alvo, `.env` é o pré-requisito (criado a partir do exemplo se não existir).
- A linha do comando começa com **tab**, não com espaços.
- `.PHONY` avisa que o alvo é um comando, e não um arquivo com esse nome.

### 3.7 E o Redis?

O plano prevê Redis para a fila de documentos, na Fase 2. Subir um serviço que ninguém usa só
acrescenta manutenção, então ele entra junto com o código que precisa dele.

---

## 4. Como testar

```bash
make            # lista os atalhos
make up         # sobe tudo e espera ficar saudável
make ps
```

Resultado obtido:
```
backend    Up (healthy)    127.0.0.1:8000->8000/tcp
db         Up (healthy)    127.0.0.1:5433->5432/tcp
frontend   Up (healthy)    127.0.0.1:3000->3000/tcp
migrate    Exited (0)
```
`Exited (0)` no `migrate` é o esperado: ele fez o trabalho e saiu.

**Hot reload:** com http://localhost:3000 aberto, mude um texto em `frontend/src/app/page.tsx`. No
nosso teste, a mudança apareceu em 1 a 2 segundos, tanto no frontend quanto no backend.

**Imagem de produção do frontend:**
```bash
docker build --target runtime -t agent-studio-frontend:prod ./frontend
docker images | grep agent-studio
```

**Verificações:** `make check` roda lint, tipos, testes e build dos dois lados.

---

## 5. Erros comuns / armadilhas

- **`port is already allocated`**: a API ou o frontend já rodam fora do Docker. Pare um dos dois.
- **Instalei um pacote e o container não vê**: só o código é montado; as dependências ficam na imagem.
  Rode `make up`, que refaz o build.
- **Mudei o `next.config.ts` ou o `package.json` e nada aconteceu**: mesmo motivo, só `src/` é montado.
- **Senha com `@`, `/` ou `:`**: quebra a `DATABASE_URL`, montada a partir do `.env`. Use letras e números.
- **`docker compose down -v`**: o `-v` apaga o volume com os dados. O `make down` não usa.
- **Pull recusado em imagem pública (`denied`)**: pode ser um login vencido salvo no Docker. Aconteceu
  aqui com o `ghcr.io`; `docker logout ghcr.io` resolve, se você não usar esse login.
- **Confiar só no `depends_on` simples**: sem `condition`, ele espera o container iniciar, não ficar pronto.

---

## 6. Perguntas de entrevista

1. **Para que serve um build multi-stage?**
   Para separar o ambiente de compilação do de execução, gerando imagens menores e mais seguras.
2. **Por que copiar o lockfile antes do código?**
   Para aproveitar o cache de camadas: as dependências só são reinstaladas quando o lockfile muda.
3. **Como um container acessa outro no Compose?**
   Pelo nome do serviço, resolvido pelo DNS da rede interna, usando a porta interna.
4. **Onde você roda as migrations num deploy?**
   Num passo separado, executado uma vez antes de a nova versão receber tráfego.
5. **Por que não rodar o container como root?**
   Para limitar o estrago se a aplicação for comprometida (princípio do menor privilégio).

---

## 7. Para ir além

- Boas práticas de build: https://docs.docker.com/build/building/best-practices/
- uv no Docker: https://docs.astral.sh/uv/guides/integration/docker/
- Experimento: rode `docker history agent-studio-backend` e veja qual camada ocupa mais espaço.
- Experimento: mude uma linha em `backend/app/main.py`, rode `docker compose build backend` e observe
  quais passos aparecem como `CACHED`. Depois faça o mesmo alterando o `pyproject.toml`.
