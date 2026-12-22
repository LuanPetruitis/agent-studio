# Fase 0 · Etapa 08 — CI no GitHub Actions

## 1. Objetivo

Fazer o GitHub conferir o projeto sozinho: a cada push, uma máquina limpa roda lint, tipos, testes e
build, e ainda sobe a stack inteira.

**O que você vai aprender:** o que é integração contínua, a anatomia de um workflow, como usar um
banco de verdade no CI e como proteger o próprio CI.

---

## 2. Conceitos

### 2.1 CI e CD

- **CI** (*Continuous Integration*): toda mudança é verificada automaticamente. É esta etapa.
- **CD** (*Continuous Delivery/Deployment*): toda mudança aprovada é preparada para ir, ou vai, para
  produção. Fica para quando houver a demo pública.

### 2.2 Anatomia

```
workflow (ci.yml)          ← disparado por um evento: push, pull_request
 └─ job (backend)          ← uma máquina virtual nova; jobs rodam em paralelo
     └─ step (Test)        ← um comando (run) ou uma action pronta (uses)
```

Cada job começa **do zero**, sem nada do anterior. É isso que acaba com o "na minha máquina
funciona": se faltou commitar um arquivo ou documentar uma variável, o CI quebra.

### 2.3 O CI também é alvo

Uma action é código de terceiros rodando com acesso ao seu repositório. Se for comprometida, pode
roubar segredos. Em apps de IA isso pesa, porque o CI costuma ter chaves de LLM, que valem dinheiro.

---

## 3. Passo a passo

O arquivo é `.github/workflows/ci.yml`. O GitHub procura workflows só nessa pasta.

### 3.1 Quando roda

```yaml
on:
  push:
    branches: [main]
  pull_request:
```
Roda no `main` e em todo pull request. Limitar o `push` ao `main` evita rodar duas vezes o mesmo
commit quando um branch tem PR aberto.

### 3.2 Proteções

```yaml
permissions:
  contents: read
```
O GitHub entrega um token ao workflow. Aqui ele só pode **ler** o código (menor privilégio).

```yaml
- uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
  with:
    persist-credentials: false
```
- A action é fixada pelo **id do commit**. Uma tag como `v7` pode ser movida para outro código; um
  commit, não. O comentário diz a versão para humanos.
- `persist-credentials: false` não deixa o token gravado na pasta do projeto.

```yaml
concurrency:
  cancel-in-progress: true
timeout-minutes: 10
```
Um push novo cancela a execução anterior, e um job travado morre em 10 minutos.

### 3.3 Job `backend`

```yaml
services:
  postgres:
    image: pgvector/pgvector:pg17
    options: >-
      --health-cmd "pg_isready -U ci -d agent_studio"
```
Um **service** é um container que vive só durante o job. É a mesma imagem do Compose, e o healthcheck
segura os passos até o banco estar pronto.

A senha `ci` está no arquivo sem problema: o banco nasce e morre em segundos, sem dados. Uma chave
de verdade iria nos **Secrets** do repositório.

```yaml
- run: uv sync --locked
- run: uv run ruff check --output-format=github .
```
- `--locked` falha se o `uv.lock` não combinar com o `pyproject.toml`.
- `--output-format=github` mostra o erro na linha exata, dentro do pull request.

As verificações vão da mais rápida para a mais lenta, para falhar cedo.

### 3.4 Job `frontend`

Usa o Node 24, a mesma versão do Dockerfile. `npm ci` instala exatamente o lockfile, enquanto
`npm install` poderia alterá-lo.

### 3.5 Job `stack`

```yaml
- run: make up
- run: curl --fail ... http://localhost:8000/health
```
Segue o README a partir de um clone limpo. É um **smoke test**: não testa detalhes, só se o sistema
liga e responde. Também evita que a documentação envelheça sem ninguém notar.

`--fail` faz o `curl` devolver erro em respostas como 503. Sem isso, o passo passaria mesmo com a API
quebrada.

```yaml
- if: failure()
  run: docker compose logs
```
Mostra os logs só quando algo dá errado. A máquina some no fim, então é a única chance de vê-los.

---

## 4. Como testar

Valide o arquivo antes de enviar:
```bash
docker run --rm -v "$PWD:/repo:ro" -w /repo rhysd/actionlint:latest
```

Depois do push, acompanhe na aba **Actions** do GitHub ou no terminal:
```bash
gh run list
gh run watch
```

Primeira execução do projeto:

| Job | Resultado | Duração |
|---|---|---|
| backend | ✅ | 35 s |
| frontend | ✅ | 41 s |
| stack | ✅ | 81 s |

Como rodam em paralelo, o total é o do mais lento, e não a soma.

**Veja o CI falhar.** Num branch, troque um texto esperado em
`frontend/src/components/api-status.test.tsx`, faça push e abra um pull request. O job `frontend` fica
vermelho e os outros continuam verdes. Depois, feche o PR.

---

## 5. Erros comuns / armadilhas

- **Passa local e falha no CI**: quase sempre é arquivo não commitado, variável que só existe no seu
  `.env` ou versão diferente de uma ferramenta.
- **O CI vermelho virou normal**: quando a equipe se acostuma, ele deixa de servir. Conserte ou
  remova a verificação.
- **Testes instáveis** (*flaky*): passam e falham sem mudança no código. Rodar de novo esconde o
  problema; geralmente é dependência de tempo ou de ordem.
- **Imprimir segredos no log**: em repositório público, o log também é público.
- **`pull_request_target` sem entender**: dá acesso a segredos a código vindo de fora. Prefira
  `pull_request`.
- **Actions fixadas nunca mais atualizadas**: o Dependabot pode abrir PRs com as versões novas.
- **Chamar o LLM a cada push**: custa dinheiro. Na Fase 4 vamos decidir quais evals rodam no CI.

---

## 6. Perguntas de entrevista

1. **O que é integração contínua e que problema resolve?**
   Verificar automaticamente cada mudança num ambiente limpo, para achar erros cedo, quando é barato
   corrigir.
2. **Como você testa código que depende de banco no CI?**
   Com um container descartável do mesmo banco usado em produção, aplicando as migrations reais.
3. **Por que fixar uma action pelo commit?**
   Porque tags podem ser alteradas. O commit garante que o código executado é o que foi revisado.
4. **O que é um smoke test?**
   Uma checagem rápida de que o sistema liga e responde, antes de testes mais profundos.
5. **Como você colocaria avaliação de LLM no CI?**
   Testes com modelo falso em todo push; evals com o modelo real em mudanças de prompt ou de modelo,
   com um limite mínimo de nota e controle de custo.

---

## 7. Para ir além

- Segurança no GitHub Actions: https://docs.github.com/en/actions/reference/security/secure-use
- Proteção de branch: o GitHub pode impedir o merge no `main` enquanto o CI não estiver verde
  (*Settings → Rules*).
- Experimento: abra o log do job `backend` e veja quais passos usaram cache na segunda execução.
- O [gitleaks](https://github.com/gitleaks/gitleaks), citado na Etapa 01, pode virar mais um job. O
  GitHub já procura segredos conhecidos em repositórios públicos.
