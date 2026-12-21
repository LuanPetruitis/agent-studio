# Fase 0 · Etapa 02 — Postgres + pgvector no Docker Compose

## 1. Objetivo

Subir o banco de dados do projeto com **um comando**, já com a extensão **pgvector** ativa,
dados persistentes e um *healthcheck*.

**O que você vai aprender:** imagem × container × volume, Docker Compose, mapeamento de portas,
healthchecks, scripts de inicialização do Postgres, e o que é um **embedding** e uma
**distância de cosseno**, a base de todo RAG.

---

## 2. Conceitos

### 2.1 Imagem, container e volume

| Conceito | Analogia | No projeto |
|---|---|---|
| **Imagem** | A "receita" congelada (SO + programa) | `pgvector/pgvector:pg17` = Postgres 17 + extensão pgvector |
| **Container** | Um processo rodando a partir da receita; **descartável** | `agent-studio-db` |
| **Volume** | Um disco que vive **fora** do container | `pgdata`, onde ficam os arquivos do banco |

O ponto-chave: containers são **efêmeros**. `docker compose down` apaga o container, e sem volume
você perderia o banco inteiro. O volume é o que dá persistência.

### 2.2 Docker Compose

Em vez de um `docker run` gigante cheio de flags, descrevemos os serviços num YAML
(`docker-compose.yml`) e rodamos `docker compose up`. Nas próximas etapas entram `backend`,
`frontend` e `redis` no mesmo arquivo, e o Compose cria uma **rede interna** onde cada serviço
acha o outro **pelo nome** (`db`, `backend`…).

### 2.3 O que é pgvector e o que é um embedding

Um **embedding** é uma lista de números (um vetor) que representa o **significado** de um texto.
Um modelo de embeddings transforma "Qual o horário do check-in?" em algo como
`[0.012, -0.33, …]` com centenas de dimensões. Textos com significado parecido viram vetores que
**apontam para direções parecidas**.

O **pgvector** adiciona ao Postgres:
- o tipo de coluna `vector(N)`;
- operadores de distância: `<->` (euclidiana), `<=>` (**cosseno**), `<#>` (produto interno negativo);
- índices aproximados (HNSW, IVFFlat) para buscar rápido entre milhões de vetores.

**Distância de cosseno** = `1 − cos(ângulo entre os vetores)`. Vai de 0 (mesma direção = mesmo
sentido) até 2 (opostos). É a métrica mais usada para texto porque ignora o "tamanho" do vetor e
olha só a direção.

Por que pgvector e não um banco vetorial separado? Veja a
[ADR 001](../decisoes/001-pgvector-como-banco-vetorial.md).

---

## 3. Passo a passo

### 3.1 `docker-compose.yml`

```yaml
services:
  db:
    image: pgvector/pgvector:pg17
```
Imagem mantida pelo projeto pgvector: é a imagem oficial do Postgres 17 com a extensão já compilada.
**Fixamos a versão** (`pg17`), nunca `latest`: assim o banco não muda de versão sozinho num `pull`.

```yaml
    container_name: agent-studio-db
    restart: unless-stopped
```
Nome fixo (fica fácil de achar no `docker ps`) e reinício automático se o Docker reiniciar,
a menos que você pare o container manualmente.

```yaml
    environment:
      POSTGRES_USER: ${POSTGRES_USER:?set POSTGRES_USER in .env}
```
O Compose lê o `.env` da raiz automaticamente e substitui `${...}`. A sintaxe `:?mensagem`
**falha com erro** se a variável não existir, o que é muito melhor do que subir um banco com
usuário vazio. A imagem do Postgres usa `POSTGRES_USER/PASSWORD/DB` para criar usuário e banco
**na primeira inicialização**.

```yaml
    ports:
      - "${POSTGRES_PORT:-5433}:5432"
```
Formato `porta_no_seu_mac:porta_no_container`. Dentro do container o Postgres sempre escuta na
5432. Aqui já havia um **Postgres local (Homebrew) usando a 5432**, então expomos o container na
**5433** e evitamos o conflito. `:-5433` é o valor padrão caso a variável não exista.

> Quem estiver **dentro** da rede do Compose (o backend, na Etapa 07) usa `db:5432`; quem está
> **fora** (você, no terminal ou no DBeaver) usa `localhost:5433`.

```yaml
    volumes:
      - pgdata:/var/lib/postgresql/data
      - ./infra/postgres/init:/docker-entrypoint-initdb.d:ro
```
- `pgdata:` é um **volume nomeado** gerenciado pelo Docker, onde o Postgres grava os dados.
- A segunda linha é um **bind mount**: a pasta do repositório aparece dentro do container. A imagem
  do Postgres executa todo `.sql`/`.sh` de `/docker-entrypoint-initdb.d` **apenas quando o volume
  está vazio** (primeira vez). `:ro` = somente leitura.

```yaml
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U $${POSTGRES_USER} -d $${POSTGRES_DB}"]
      interval: 5s
      retries: 10
      start_period: 10s
```
"Container rodando" ≠ "banco aceitando conexões": o Postgres leva alguns segundos para iniciar.
O healthcheck roda `pg_isready` periodicamente e marca o container como `healthy`. Na Etapa 07 o
backend vai usar `depends_on: condition: service_healthy` para só subir depois do banco.
O `$$` é um escape: escreve um `$` literal para a variável ser lida **dentro** do container, e não
substituída pelo Compose.

### 3.2 `infra/postgres/init/01-extensions.sql`

```sql
CREATE EXTENSION IF NOT EXISTS vector;
```
Extensões do Postgres precisam ser **ativadas por banco**. O prefixo `01-` define a ordem caso
existam vários scripts. `IF NOT EXISTS` torna o comando idempotente (pode rodar duas vezes sem erro).
Na Etapa 04 a migration do Alembic também vai garantir a extensão, para bancos que não nasceram
deste Compose (ex.: Neon em produção).

### 3.3 `.env.example`

`POSTGRES_PORT` passou para `5433` e o `DATABASE_URL` agora aponta para `localhost:5433`.

---

## 4. Como testar

```bash
cp .env.example .env              # se ainda não existir
docker compose up -d --wait db    # --wait espera ficar healthy
docker compose ps                 # STATUS: Up (healthy), PORTS: 0.0.0.0:5433->5432
```

Confira a extensão:
```bash
docker compose exec db psql -U agent_studio -d agent_studio \
  -c "SELECT extname, extversion FROM pg_extension WHERE extname='vector';"
```

**Experimento: busca semântica em miniatura.** Abra o psql
(`docker compose exec db psql -U agent_studio -d agent_studio`) e rode:

```sql
CREATE TABLE demo_items (id serial PRIMARY KEY, label text, embedding vector(3));
INSERT INTO demo_items (label, embedding) VALUES
  ('gato',     '[0.9, 0.1, 0.0]'),
  ('cachorro', '[0.8, 0.2, 0.1]'),
  ('carro',    '[0.0, 0.1, 0.9]');

-- quem está mais perto de "felino"?
SELECT label, embedding <=> '[0.85, 0.15, 0.0]' AS cosine_distance
FROM demo_items ORDER BY 2;
```

Resultado obtido neste projeto:

| label | cosine_distance |
|---|---|
| gato | 0.0020 |
| cachorro | 0.0097 |
| carro | 0.9808 |

Imagine que a 1ª dimensão é "é animal", a 2ª "é doméstico" e a 3ª "é veículo". Embeddings reais
têm centenas de dimensões que o modelo aprende sozinho (e que não têm nomes), mas a ideia é a mesma:
**perguntar ao banco "quais trechos significam algo parecido com a pergunta?"**. Isso é o coração
do RAG da Fase 2.

**Teste de persistência:**
```bash
docker compose down && docker compose up -d --wait db
docker compose exec db psql -U agent_studio -d agent_studio -c "SELECT count(*) FROM demo_items;"
# 3 → os dados sobreviveram porque estão no volume
docker compose exec db psql -U agent_studio -d agent_studio -c "DROP TABLE demo_items;"
```

---

## 5. Erros comuns / armadilhas

- **`port is already allocated` / `address already in use`**: outra coisa usa a porta (aqui, um
  Postgres local na 5432). Troque a porta do host no `.env`, não a do container.
- **Mudei `POSTGRES_PASSWORD` no `.env` e não funciona**: usuário e senha só são criados na
  **primeira** inicialização do volume. Ou você altera a senha via SQL, ou recria o volume:
  `docker compose down -v` (⚠️ **apaga todos os dados**).
- **O script de init não rodou**: pelo mesmo motivo, ele só roda com volume vazio.
- **`docker compose down -v` sem querer**: o `-v` remove os volumes. Use `down` sem `-v` no dia a dia.
- **Usar `latest`**: um `docker pull` pode trocar a versão maior do Postgres e o volume antigo
  deixa de ser compatível.
- **Variável em shell zsh** (aconteceu aqui): `P="docker compose exec ..."; $P` não funciona no zsh,
  que não separa a string em palavras. Use uma função: `P(){ docker compose exec ... "$@"; }`.

---

## 6. Perguntas de entrevista

1. **Qual a diferença entre imagem, container e volume?**
   Imagem é o template imutável; container é a instância em execução (descartável); volume é o
   armazenamento persistente que sobrevive ao container.
2. **O que é um embedding e por que usar distância de cosseno?**
   Um vetor que representa o significado de um texto. O cosseno compara a direção dos vetores,
   ignorando a magnitude, o que funciona bem para similaridade semântica.
3. **Por que usar pgvector em vez de um banco vetorial dedicado?**
   Um serviço a menos, transações e filtros junto com os dados relacionais, busca híbrida em SQL.
   Banco dedicado compensa em escala muito grande ou com recursos específicos.
4. **Para que serve um healthcheck?**
   Diferenciar "processo de pé" de "serviço pronto", para orquestradores e dependências só
   enviarem tráfego quando o serviço realmente responde.
5. **Como o backend acha o banco dentro do Docker Compose?**
   Pelo nome do serviço (`db`), resolvido pelo DNS da rede interna que o Compose cria.

---

## 7. Para ir além

- README do pgvector (operadores, índices HNSW × IVFFlat): https://github.com/pgvector/pgvector
- Calcule à mão a distância de cosseno entre `[0.9, 0.1, 0]` e `[0.85, 0.15, 0]` e compare com o
  resultado do banco.
- Conecte um cliente gráfico (DBeaver, TablePlus) em `localhost:5433` com as credenciais do `.env`.
- Leia a referência do Compose sobre `healthcheck` e `depends_on`: vamos usar na Etapa 07.
