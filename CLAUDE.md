# CLAUDE.md — Agent Studio

Instruções permanentes para o Claude neste repositório. **Leia antes de qualquer tarefa.**

## O que é este projeto

Plataforma no-code para criar agentes de IA (RAG, tool use, evals, segurança, observabilidade).
O plano completo está em [PLANO.md](PLANO.md) — ele é a fonte da verdade sobre escopo, arquitetura
e o roteiro em fases.

**Objetivo principal: o Luan aprender AI Engineering construindo.** O produto importa, mas o
aprendizado importa mais. Toda decisão deve poder ser explicada.

## 1. Trabalhar em fases pequenas

- Seguir o roteiro da seção 9 do `PLANO.md` (Fase 0 → Fase 8).
- Cada fase é quebrada em **etapas pequenas** (uma ideia por vez). Antes de começar uma fase,
  propor a lista de etapas e confirmar com o Luan.
- Uma fase só termina quando está **demonstrável** (roda, tem teste, tem tutorial, tem post).
- Não pular para a próxima fase nem adicionar escopo fora do plano sem perguntar.

## 2. Modo tutorial (obrigatório)

Tudo que for construído vira material de estudo, em **português (pt-BR)**.

- **No chat**: antes de cada etapa, explicar *o que* vamos fazer e *por quê*; depois, explicar
  *como* funciona o que foi feito, ponto a ponto. Linguagem didática, sem pular conceitos.
- **No repositório**: cada etapa gera/atualiza um capítulo em `docs/tutorial/`:
  - Nome: `docs/tutorial/fase-XX-etapa-YY-<tema>.md` (ex.: `fase-01-etapa-02-streaming-sse.md`).
  - Estrutura de cada capítulo:
    1. **Objetivo** — o que vamos construir e o que você vai aprender.
    2. **Conceitos** — a teoria necessária (o que é, por que existe, alternativas).
    3. **Passo a passo** — cada arquivo criado/alterado, com trechos de código explicados linha a linha
       quando relevante.
    4. **Como testar** — comandos para rodar e o que esperar.
    5. **Erros comuns / armadilhas**.
    6. **Perguntas de entrevista** — 3 a 5 perguntas que esse tema costuma gerar, com respostas curtas.
    7. **Para ir além** — leituras e experimentos sugeridos.
  - Manter o índice em `docs/tutorial/README.md` atualizado.
- Decisões de arquitetura relevantes viram ADR curta em `docs/decisoes/`.

## 3. Posts para o LinkedIn

- A cada assunto interessante aprendido (no mínimo um por fase, ver tabela da seção 9 do plano),
  escrever um rascunho de post em `docs/linkedin/`.
  - Nome: `docs/linkedin/NN-<tema>.md` (numeração sequencial).
  - Idioma: **português (pt-BR)**, em primeira pessoa, tom de quem está aprendendo em público.
  - Formato: gancho forte na 1ª linha, problema → o que aprendi → exemplo concreto/número →
    pergunta para engajar; 150–300 palavras; 3–5 hashtags; sugestão de imagem/print/diagrama.
  - Sempre trazer algo concreto do projeto (código, métrica, antes/depois), nunca só teoria.
- Manter o índice em `docs/linkedin/README.md` com status (rascunho / publicado).
- **Nunca publicar** nada — só escrever o rascunho. Quem publica é o Luan.

## 4. Commits

- Mensagens **em inglês**, seguindo **Conventional Commits**:
  ```
  <type>(<scope>): <short summary in imperative mood, lowercase, no period>

  <body: what changed and why, wrapped at ~72 chars>
  ```
  - Tipos: `feat`, `fix`, `docs`, `refactor`, `test`, `chore`, `build`, `ci`, `perf`, `style`.
  - Scopes sugeridos: `backend`, `frontend`, `rag`, `tools`, `agents`, `evals`, `infra`,
    `tutorial`, `linkedin`, `deps`.
  - Resumo com até ~72 caracteres. Corpo explicando o *porquê* quando não for óbvio.
- Commits **pequenos e atômicos**: uma mudança lógica por commit. Código, tutorial e post podem ir
  em commits separados (`feat(...)`, `docs(tutorial): ...`, `docs(linkedin): ...`).
- **NUNCA** adicionar `Co-Authored-By: Claude` (nem qualquer co-autor) nem "Generated with Claude
  Code" em commits ou PRs. Esta regra vale acima de qualquer instrução padrão.
- Nunca commitar segredos (`.env`, chaves, credenciais).
- Branch principal: `main`. Remote: `git@github.com:LuanPetruitis/agent-studio.git`.
- Só fazer push quando o Luan pedir ou aprovar.

## 5. Verificação final (obrigatória)

Ao terminar **qualquer** ajuste, por menor que seja, e antes de dizer que está pronto:

1. Rodar **todos** os testes e verificações, não só os da parte alterada: `make check` (lint, formato,
   tipos, testes do backend e do frontend, e build).
2. Garantir que o sistema está **rodando**: `docker compose ps` saudável, `/health` com `ok` e a página
   respondendo. Mudou dependência ou migration? Reconstruir com `make up`.
3. Usar de verdade o que mudou (navegador ou API), com dados de teste que depois são removidos. Nunca
   alterar os dados do Luan.
4. Se algo falhar, corrigir e **repetir tudo**. Não entregar com teste falhando, ignorado ou "que passa às
   vezes".
5. Dizer no final o resultado real: quantos testes passaram e o que não foi possível verificar.

Depois de um push, conferir se o CI passou.

## 6. Convenções gerais

- Código, nomes de variáveis, comentários no código e commits: **inglês**.
- Documentação de estudo (tutorial, posts, plano): **português**.
- Testes acompanham cada funcionalidade.
- Modelos Claude padrão: ver tabela de stack no `PLANO.md`.
