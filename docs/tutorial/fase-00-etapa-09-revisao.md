# Fase 0 · Etapa 09 — Revisão da fase

## 1. Objetivo

Ligar as oito etapas numa visão só e treinar a explicação do projeto em voz alta. Nenhum código novo.

**O que você vai aprender:** a contar a arquitetura como uma história e a descobrir o que ainda não
domina, antes de a Fase 1 depender disso.

---

## 2. Conceitos

### 2.1 O que existe agora

```
navegador ── localhost:3000 ──► frontend (Next.js)     entrega a página
    │
    └─────── localhost:8000 ──► backend (FastAPI)      GET /health
                                    │
                                    └── db:5432 ─────► Postgres + pgvector
```

### 2.2 Para que cada peça serve num app de IA

| Etapa | Peça | Onde a IA vai usar |
|---|---|---|
| 01 | Configuração fora do código | chave do LLM |
| 02 | Postgres + pgvector | vetores dos documentos (Fase 2) |
| 03 | API assíncrona | esperar o LLM sem travar o servidor (Fase 1) |
| 04 | Sessões e migrations | agentes, versões e conversas (Fase 1) |
| 05 | Testes com dublês | testar o código com um LLM falso (Fase 1) |
| 06 | Client Components e CORS | chat com streaming (Fase 1) |
| 07 | Compose | fila de documentos (Fase 2) |
| 08 | CI | rodar evals (Fase 4) |

### 2.3 As ideias que se repetem

Quatro princípios apareceram em várias etapas. Vale mais guardá-los do que os comandos:

1. **Falhe cedo.** Configuração inválida derruba a partida; migration com erro impede a API de subir.
2. **Menor privilégio.** Container sem root, porta só no seu Mac, CI que só lê, CORS com lista.
3. **Reprodutível.** Lockfiles, versões fixas, migrations e containers.
4. **Prove, não suponha.** Derrubamos o banco, quebramos o código e rodamos o README num clone limpo.

---

## 3. Passo a passo: o caminho de uma requisição

Tente explicar cada passo **antes** de abrir a etapa indicada.

1. Você roda `make up`. O Compose sobe o banco e espera o healthcheck. *(02, 07)*
2. O `migrate` aplica as migrations e termina. Só então a API sobe. *(04, 07)*
3. A API lê e valida a configuração, e o `lifespan` cria o pool de conexões. *(03, 04)*
4. Você abre `localhost:3000`. O servidor Next entrega o HTML com "Verificando…". *(06)*
5. O React assume a página (hidratação), e o `useEffect` chama `localhost:8000/health`. *(06)*
6. Como a porta é outra, o navegador envia o cabeçalho `Origin`. O middleware de CORS o autoriza. *(06)*
7. O FastAPI injeta uma sessão, que pega uma conexão do pool. O `pre_ping` confere se ela vive. *(03, 04)*
8. A consulta devolve a versão do pgvector, e o Pydantic monta o JSON. *(02, 03)*
9. A conexão volta ao pool, a resposta chega e o cartão fica verde. *(04, 06)*

---

## 4. Como testar

**O sistema:**
```bash
make up       # tudo saudável
make check    # 22 testes no backend, 5 no frontend
```

**Você.** Marque o que consegue explicar em um minuto, sem consultar:

- [ ] Por que o `.env` não vai para o git e o `.env.example` vai.
- [ ] O que é um embedding e por que "gato" fica perto de "cachorro".
- [ ] Por que `async` ajuda ao esperar um LLM, mas não acelera a CPU.
- [ ] A diferença entre engine e sessão.
- [ ] Por que ter testes unitários **e** de integração.
- [ ] O que o CORS protege e o que não protege.
- [ ] O que `localhost` significa dentro de um container.
- [ ] Por que as migrations rodam num passo separado.

O que não conseguir, releia na etapa e tente de novo no dia seguinte.

---

## 5. Erros comuns / armadilhas

Os tropeços **reais** desta fase, que rendem boas histórias em entrevista:

| O que aconteceu | Lição | Etapa |
|---|---|---|
| A porta 5432 já estava ocupada | mude a porta do host, não a do container | 02 |
| O `mypy` estrito deixou passar um tipo errado | teste também as suas ferramentas | 05 |
| O npm acusou conflito com o Node 25 | entenda a causa antes de usar `--force` | 06 |
| O teste de CORS travou por outro motivo | confirme que o teste falha pela razão certa | 06 |
| O banco estava aberto para a rede local | `5433:5432` publica para todos; use `127.0.0.1:` | 07 |
| Uma imagem pública foi recusada | um login vencido pode bloquear até o que é público | 07 |

---

## 6. Perguntas de entrevista

1. **Me conte sobre um projeto seu.** Um roteiro de um minuto:
   *"O Agent Studio é uma plataforma para criar agentes de IA sem código. O backend é FastAPI
   assíncrono, o frontend é Next.js e uso Postgres com pgvector como banco relacional e vetorial. A
   base está pronta, com testes, containers e CI, e agora estou construindo o agente em si."*
   Conte sempre o que está pronto e o que ainda é plano.
2. **Por que montar toda essa base antes da IA?**
   Porque qualidade de LLM se melhora por experimentação. Sem testes, versões e ambiente
   reprodutível, não dá para saber se uma mudança ajudou.
3. **Qual decisão técnica você defenderia?**
   Usar pgvector: um banco só, filtro por agente e exclusão na mesma transação. Eu reavaliaria com
   um volume muito maior de vetores ([ADR 001](../decisoes/001-pgvector-como-banco-vetorial.md)).
4. **O que você faria diferente?**
   Uma resposta honesta: publicaria as portas só em `127.0.0.1` desde o começo. O problema ficou
   aberto da Etapa 02 até a 07.

---

## 7. Para ir além

**O que vem na Fase 1:** criar agentes, conversar com eles e ver a resposta aparecer aos poucos.
Entram a Messages API da Anthropic, o streaming e as primeiras tabelas.

**Para se preparar:**
- Crie uma chave de API em https://platform.claude.com e defina um limite de gasto. Ela vai no `.env`,
  nunca no chat nem no git.
- Leia a introdução da Messages API: https://platform.claude.com/docs

**Desafio:** rode `make down`, clone o repositório em **outra pasta** e suba tudo seguindo só o README,
como faria alguém que acabou de achar o projeto. Algo ficou confuso? Melhore o README.
