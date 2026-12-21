# Fase 0 · Etapa 01 — Estrutura do monorepo, README e variáveis de ambiente

## 1. Objetivo

Preparar o "terreno" do projeto antes de escrever qualquer código:

- um **README** que explica o que é o projeto e como ele está organizado;
- um **`.env.example`** que documenta toda a configuração necessária;
- um **`.editorconfig`** para manter a formatação consistente;
- (já feito antes) um **`.gitignore`** que impede segredos de irem para o GitHub.

**O que você vai aprender:** monorepo × multirepo, o princípio de configuração do *12-factor app*,
por que `.env` nunca é commitado e por que o git não versiona pastas vazias.

---

## 2. Conceitos

### 2.1 Monorepo × multirepo

| | Monorepo | Multirepo |
|---|---|---|
| O que é | Backend, frontend e docs no **mesmo** repositório | Um repositório por serviço |
| Vantagens | Uma mudança que mexe na API e na tela vira **um commit só**; um CI; fácil de navegar | Deploys e permissões independentes; repositórios menores |
| Desvantagens | CI precisa saber o que mudou; o repo cresce | Mudanças coordenadas viram vários PRs; versões desalinhadas |

Escolhemos **monorepo** porque somos um time de uma pessoa, as fases mexem em backend e frontend
juntos, e para portfólio é muito melhor alguém abrir um único link e ver tudo.

### 2.2 Configuração no ambiente (12-factor, fator III)

O [12-factor app](https://12factor.net/pt_br/config) diz: **tudo que muda entre ambientes**
(senha do banco, URL da API, portas, chaves) fica em **variáveis de ambiente**, não no código.

Por quê?
- O **mesmo código** roda no seu Mac, no CI e em produção; só o ambiente muda.
- Segredos **não vão parar no git**. Uma chave commitada num repo público é encontrada por bots
  em minutos, e apagar o commit não resolve (ela continua no histórico).

Teste rápido do 12-factor: *"Eu poderia tornar este repositório público agora sem vazar nenhuma
credencial?"* Se sim, a configuração está separada do código.

### 2.3 `.env` × `.env.example`

| Arquivo | Vai pro git? | Conteúdo |
|---|---|---|
| `.env` | ❌ nunca | Valores **reais** da sua máquina |
| `.env.example` | ✅ sim | Os **nomes** das variáveis, com valores de exemplo e comentários |

O `.env.example` é um **contrato**: quem clona o repo roda `cp .env.example .env` e sabe exatamente
o que precisa preencher.

### 2.4 Por que não criamos `backend/` e `frontend/` agora?

O git versiona **arquivos**, não pastas. Uma pasta vazia simplesmente não aparece no commit.
O truque comum é colocar um `.gitkeep` dentro, mas o `create-next-app` (Etapa 06) recusa criar
o projeto numa pasta que já tenha arquivos desconhecidos. Então cada pasta nasce na etapa em que
recebe código de verdade, e por enquanto ela só aparece documentada no README.

---

## 3. Passo a passo

### 3.1 `README.md`

Seções e por que cada uma existe:

- **Descrição em 2 linhas**: o que é o produto, antes de qualquer detalhe técnico.
- **Links** para o plano, o tutorial e as decisões: o README é um índice, não um livro.
- **Status por fase**: mostra progresso (ótimo para quem chega pelo LinkedIn).
- **Stack** e **estrutura de pastas**: o mapa mental do projeto.
- **Como rodar**: por enquanto só o `cp .env.example .env`; cresce a cada etapa.

### 3.2 `.env.example`

```bash
POSTGRES_USER=agent_studio
POSTGRES_PASSWORD=change-me
POSTGRES_DB=agent_studio
POSTGRES_PORT=5432
```
Usadas pela imagem oficial do Postgres no Docker (Etapa 02): na primeira inicialização ela cria
o usuário, a senha e o banco com esses nomes. `change-me` deixa óbvio que é um valor de exemplo.

```bash
DATABASE_URL=postgresql+asyncpg://agent_studio:change-me@localhost:5432/agent_studio
```
A *connection string* que o backend vai usar. Lendo por partes:

| Parte | Significado |
|---|---|
| `postgresql+asyncpg` | Banco Postgres, acessado pelo driver **assíncrono** `asyncpg` (Etapa 04) |
| `agent_studio:change-me` | usuário:senha |
| `@localhost:5432` | host:porta. Dentro do Docker Compose o host vira `db` (nome do serviço) |
| `/agent_studio` | nome do banco |

```bash
BACKEND_PORT=8000
CORS_ORIGINS=http://localhost:3000
```
**CORS** (*Cross-Origin Resource Sharing*): o navegador bloqueia por padrão que uma página em
`localhost:3000` chame uma API em `localhost:8000` (origens diferentes). O backend precisa dizer
explicitamente "aceito chamadas desta origem". Veremos isso na prática na Etapa 06.

```bash
NEXT_PUBLIC_API_URL=http://localhost:8000
```
No Next.js, **só** variáveis com prefixo `NEXT_PUBLIC_` chegam ao navegador. Tudo que chega ao
navegador é público: qualquer pessoa vê com F12. Por isso **nunca** coloque chave de API em
`NEXT_PUBLIC_*`. (Esse é exatamente o motivo de, na Fase 3, as chaves das ferramentas ficarem só
no backend.)

Repare que **ainda não** existe `ANTHROPIC_API_KEY`: cada variável entra na etapa que a usa.

### 3.3 `.editorconfig`

Arquivo lido pela maioria dos editores (VS Code com extensão, JetBrains nativamente). Garante:
UTF-8, quebra de linha `LF` (evita diffs gigantes entre Windows e Mac), 2 espaços em geral,
**4 espaços em Python** (padrão PEP 8) e **tab em Makefile** (obrigatório: o `make` não aceita
espaços).

### 3.4 `.gitignore` (revisão)

A regra que protege o projeto:

```gitignore
.env
.env.*
!.env.example
```
Ignora `.env`, `.env.local`, `.env.production`… e a linha com `!` **re-inclui** o `.env.example`.
A ordem importa: a negação precisa vir depois da regra que ela desfaz.

---

## 4. Como testar

```bash
cp .env.example .env
git status          # .env NÃO deve aparecer na lista
git check-ignore -v .env
# .gitignore:2:.env   .env   ← prova de que está ignorado
```

---

## 5. Erros comuns / armadilhas

- **Commitar o `.env` "só desta vez"**: mesmo apagando depois, o segredo fica no histórico.
  Se acontecer, **revogue a chave** primeiro; reescrever o histórico vem depois.
- **Esquecer de atualizar o `.env.example`** ao criar uma variável nova: o próximo dev (ou o CI)
  quebra sem saber por quê.
- **Colocar segredo em `NEXT_PUBLIC_*`**: ele vai parar no JavaScript enviado ao navegador.
- **Achar que `.gitignore` remove arquivos já versionados**: ele só ignora arquivos *não rastreados*.
  Para parar de versionar: `git rm --cached arquivo`.

---

## 6. Perguntas de entrevista

1. **Onde você guarda configuração e segredos de uma aplicação?**
   Em variáveis de ambiente (12-factor). Em dev, num `.env` fora do git; em produção, no gerenciador
   de segredos da plataforma (Secrets Manager, Vault, secrets do Railway/Fly).
2. **Vazou uma chave no GitHub. O que você faz?**
   Revoga/rotaciona a chave imediatamente; depois remove do histórico; investiga uso indevido.
   A ordem importa: a chave já deve ser considerada comprometida.
3. **Monorepo ou multirepo? Quando usar cada um?**
   Monorepo quando os componentes evoluem juntos e o time é pequeno ou compartilha ferramentas;
   multirepo quando os times e os ciclos de deploy são independentes.
4. **Por que variáveis `NEXT_PUBLIC_` são perigosas?**
   Elas são embutidas no bundle do navegador: qualquer usuário consegue lê-las.

---

## 7. Para ir além

- Leia os 12 fatores completos: https://12factor.net/pt_br/ (são curtos, uns 20 minutos).
- Experimente o [gitleaks](https://github.com/gitleaks/gitleaks) para procurar segredos no
  histórico de um repositório. Podemos colocá-lo no CI na Etapa 08.
- Compare com repositórios conhecidos: veja como o README de projetos open source de IA
  (ex.: LangChain, Open WebUI) organiza "status", "stack" e "como rodar".
