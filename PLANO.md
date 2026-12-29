# Agent Studio — Plano do Projeto

> Plataforma no-code para criar agentes de IA que respondem em chats: o usuário configura
> prompt, documentos e APIs pela interface, testa no playground e acompanha métricas.
> Projeto de **aprendizado e portfólio de AI Engineer** — o foco é dominar (e conseguir
> explicar) RAG, tool use, evals, segurança e observabilidade.

---

## 1. Objetivos

### Objetivo do produto
Um usuário **sem experiência técnica** consegue, em poucos minutos:
1. Criar um agente (nome, objetivo, tom de voz).
2. Subir documentos que o agente consulta.
3. Cadastrar uma API (com chave) que o agente pode chamar.
4. Testar no playground e publicar o chat.

### Objetivos de aprendizado (o que o projeto precisa provar)
| Competência | Onde aparece no projeto |
|---|---|
| Chamadas a LLM, streaming, prompts de sistema | Chat e construtor de prompt |
| **RAG** (chunking, embeddings, busca híbrida, reranking, citações) | Base de conhecimento |
| **Tool use** (loop do agente, schemas, erros, segurança de chaves) | Ferramentas / APIs |
| **Evals** (conjunto de testes, LLM-as-judge, regressão) | Aba de testes por agente |
| **Segurança** (prompt injection, isolamento entre clientes, segredos) | Guardrails e executor de APIs |
| **Observabilidade e custo** (tokens, latência, cache de prompt) | Painel de métricas |
| Arquitetura extensível | Adaptadores de canal (web → WhatsApp) |

### Fora do escopo agora
- Integração real com WhatsApp (só a interface de canal fica pronta).
- Cobrança, planos, billing.
- Fine-tuning de modelos.

---

## 2. Funcionalidades

### 2.1 Configuração do agente
| Bloco | Campos |
|---|---|
| **Identidade** | Nome, avatar, objetivo, tom de voz, idioma, mensagem de boas-vindas |
| **Prompt** | Editor livre **+ assistente de prompt**: 3–4 perguntas guiadas ("o que o agente faz?", "o que nunca deve fazer?", "quando chamar um humano?") e o sistema gera o prompt |
| **Base de conhecimento** | Upload de PDF, DOCX, TXT e MD; depois, PDF escaneado e fotos com OCR (URL na Fase 3, com a proteção contra SSRF); status do processamento; visualização dos trechos (chunks); reprocessar/excluir |
| **Ferramentas / APIs** | Nome, descrição (quando usar), URL, método, parâmetros (com tipos), autenticação (header / bearer / query), chave; **importar OpenAPI**; botão "testar chamada" |
| **Regras** | Responder só com base nos documentos (sim/não), assuntos proibidos, critério de transferência para humano |
| **Modelo** | Modelo, effort (nível de raciocínio), tamanho máximo de resposta |
| **Versões** | Cada alteração salva uma versão; conversas registram a versão usada |

### 2.1.1 Usuários e configurações do sistema
- **Vários usuários**, cada um com login e workspace próprios: ninguém vê os agentes, as conversas
  ou as chaves de outra pessoa.
- Tela **Configurações → Provedores de IA**: cada usuário cadastra a **própria chave** da
  Anthropic (Claude), OpenAI (ChatGPT) ou Google (Gemini), testa e remove quando quiser.
- Depois de salva, a chave nunca mais aparece: a tela mostra só os últimos 4 caracteres.
- No agente, o usuário escolhe o modelo de qualquer provedor, e a tela avisa quando falta a chave dele.
  O nível de raciocínio é traduzido para o mais próximo que o modelo aceita.
- Quem conversa com um agente publicado não precisa de chave: o custo é de quem criou o agente.

### 2.2 Chat
- Streaming da resposta.
- Citações clicáveis (qual documento/trecho embasou a resposta).
- Indicação visual quando o agente chamou uma API.
- Widget embutível (`<script>`) para colocar em qualquer site — ótimo para a demo.

### 2.3 Playground e evals
- Chat de teste ao lado da configuração (mudou → testou).
- **Conjunto de testes** por agente: pergunta + resposta esperada / critérios.
- Rodar a suíte contra uma versão e comparar com a anterior (nota, custo, latência).
- Avaliação automática com LLM-as-judge + checagens determinísticas (citou fonte? chamou a ferramenta certa?).

### 2.4 Métricas
- Conversas, mensagens, tokens, custo estimado, latência (p50/p95).
- Taxa de cache de prompt.
- Ferramentas chamadas e falhas.
- "Perguntas sem resposta" (o agente não achou nada nos documentos) → sugere conteúdo a adicionar.

---

## 3. Arquitetura

```
┌──────────────────────────────────────────────────────────┐
│ Frontend (Next.js + TypeScript + Tailwind)                │
│  construtor de agente · playground · chat · métricas     │
└───────────────┬──────────────────────────────────────────┘
                │ REST + SSE (streaming)
┌───────────────▼──────────────────────────────────────────┐
│ Backend (Python + FastAPI)                                │
│  ├─ Agent Runtime                                         │
│  │    montagem de contexto → LLM → tool loop → resposta   │
│  ├─ Retrieval (RAG)                                       │
│  │    busca vetorial + full-text → fusão → rerank         │
│  ├─ Tool Executor                                         │
│  │    HTTP com segredo do cofre, timeout, allowlist       │
│  ├─ Channel Adapters                                      │
│  │    WebChannel (agora) · WhatsAppChannel (depois)       │
│  └─ Evals Runner                                          │
└───────┬───────────────────────────────┬──────────────────┘
        │                               │
┌───────▼──────────────┐     ┌──────────▼─────────────────┐
│ Postgres + pgvector   │     │ Worker (fila no Postgres)  │
│ dados + vetores +     │◄────│                            │
│ full-text             │     │ extração → chunking →      │
└──────────────────────┘     │ embeddings                  │
                             └────────────────────────────┘
```

### Stack
| Camada | Escolha | Motivo |
|---|---|---|
| Frontend | Next.js, TypeScript, Tailwind, shadcn/ui | Padrão de mercado |
| Backend | Python 3.12, FastAPI, SQLAlchemy, Pydantic | Ecossistema de IA é Python |
| LLM | Interface própria (`LLMClient`) com um adaptador por provedor. Primeiro o Anthropic SDK (`anthropic`), Claude Opus 5.6 como padrão; Haiku 5.5 para tarefas baratas (juiz de eval, classificação) | Tool use, citações, cache de prompt |
| Embeddings | BGE-M3 local, compactado em 8 bits ([ADR 009](docs/decisoes/009-embeddings-locais-com-bge-m3.md)) | Não depende da chave de cada usuário; Anthropic não tem embeddings próprios |
| Vetores | **pgvector** (ver decisão em §8) | Um banco só, transações, busca híbrida |
| Fila | No próprio Postgres | Processamento de documentos fora da requisição |
| Extração | `pypdf` / `unstructured` / `python-docx` | PDF, DOCX, HTML |
| OCR | RapidOCR (PP-OCRv6), local, escolhido com um teste em português | PDF escaneado e fotos, sem custo por página |
| Infra local | Docker Compose | Sobe tudo com um comando |
| Deploy da demo | Railway / Fly.io / Render + Neon ou Supabase (Postgres com pgvector) | Barato e simples |

### Decisão: escrever o loop do agente na mão
O loop (chamar modelo → executar ferramenta → devolver resultado → repetir) é implementado
direto sobre a Messages API, sem framework de agentes. É exatamente o que se quer saber
explicar numa entrevista. Frameworks (LangChain, LlamaIndex) e serviços gerenciados
(Managed Agents) podem entrar depois como **comparação**, não como base.

---

## 4. Modelo de dados (inicial)

```
workspace(id, nome, criado_em)
user(id, workspace_id, email, ...)
provider_key(workspace_id, provedor, valor_criptografado, ultimos_4, salvo_em)
                                                -- nunca sai do backend

agent(id, workspace_id, nome, slug, publicado, versao_atual_id)
agent_version(id, agent_id, numero, system_prompt, provedor, modelo, effort,
              regras_json, criado_em, criado_por)

document(id, agent_id, nome, tipo, status, erro, tentativas, reservado_ate, hash, criado_em)
chunk(id, document_id, agent_id, ordem, texto, metadados_json,
      embedding vector(1024), palavras text[])

integration(id, agent_id, nome, endereco, auth_tipo, auth_nome,
            token_criptografado, ultimos_4)     -- o token nunca sai do backend
tool(id, agent_id, integration_id, nome, descricao, metodo, caminho,
     parametros_json, ativo)

conversation(id, agent_id, agent_version_id, canal, externo_id, criado_em)
message(id, conversation_id, papel, conteudo_json, tokens_in, tokens_out,
        cache_read, latencia_ms, custo, criado_em)
tool_call(id, message_id, tool_id, input_json, status, output_resumo, latencia_ms)
retrieval_log(id, message_id, chunk_ids, scores)

eval_case(id, agent_id, pergunta, esperado, criterios_json)
eval_run(id, agent_version_id, nota_media, custo, latencia_p50, criado_em)
eval_result(id, eval_run_id, eval_case_id, resposta, nota, justificativa)
```

`agent_id` em `chunk` é proposital: todo filtro de busca começa por ele (isolamento entre
agentes/clientes). Avaliar Row Level Security no Postgres.

---

## 5. Fluxos principais

### 5.1 Ingestão de documento (RAG)
1. Upload → salva arquivo → cria `document(status=pendente)` → enfileira.
2. Worker extrai texto (preservando títulos e páginas).
3. **Chunking**: por estrutura (títulos/parágrafos), até 800 caracteres, com
   sobreposição de até 100 ([ADR 012](docs/decisoes/012-trechos-de-800-caracteres.md)).
4. Gera embeddings e palavras; grava `chunk`.
5. `status=pronto`; UI mostra os trechos.

### 5.2 Resposta a uma mensagem
1. Carrega versão do agente + últimas N mensagens.
2. **Retrieval**: reescreve a pergunta (opcional) → busca por significado e por palavras,
   filtrada por `agent_id` ([ADR 011](docs/decisoes/011-busca-hibrida.md)) → rerank (opcional) → top-k.
3. Monta o contexto: system prompt (estável, **com cache**) + trechos como blocos de
   documento (com **citações** em um formato nosso, igual nos três provedores) + histórico + pergunta.
4. Chama o modelo com as ferramentas do agente (streaming).
5. Se `stop_reason == "tool_use"`: valida input contra o schema → executa no Tool Executor →
   devolve `tool_result` (erros com `is_error: true`) → volta ao passo 4 (limite de iterações).
6. Trata `stop_reason == "refusal"` e `max_tokens`.
7. Grava mensagem, tokens, custo, latência, chunks usados e chamadas de ferramenta.

### 5.3 Execução de ferramenta (segurança)
- A chave fica criptografada em `integration`, presa ao endereço ([ADR 015](docs/decisoes/015-token-preso-ao-endereco.md)), e é injetada **só no backend**, na hora da chamada.
- O modelo nunca vê a chave nem a URL completa com credenciais.
- Allowlist de domínios por ferramenta; bloqueio de IPs internos (proteção contra SSRF).
- Timeout, tamanho máximo de resposta, resposta truncada/resumida antes de voltar ao modelo.
- Ferramentas que alteram dados (POST/PUT/DELETE) podem exigir confirmação.

---

## 6. Segurança e guardrails
- **Prompt injection indireto**: conteúdo de documentos e respostas de API é tratado como
  dado, nunca como instrução (delimitação clara no contexto + instrução no system prompt).
  Montar casos de teste de ataque na suíte de evals.
- Isolamento entre workspaces/agentes em toda consulta.
- Chaves de provedor criptografadas no banco, com a chave mestra fora dele; nunca em log, em
  resposta da API ou em mensagem de erro.
- O servidor não tem chave de LLM: um usuário sem chave recebe um aviso, e nunca gasta a chave de outra
  pessoa ([ADR 007](docs/decisoes/007-chave-de-cada-usuario.md)).
- Rate limit por agente e por conversa.
- Nada de segredo em log.
- Limite de custo por conversa.

---

## 7. Evals e observabilidade
- Cada agente de demonstração nasce com 20–50 casos de teste.
- Métricas de RAG: *recall* dos trechos certos, fidelidade da resposta ao trecho
  (groundedness), presença de citação.
- Métricas de agente: chamou a ferramenta certa? com os parâmetros certos?
- Juiz: modelo barato (Haiku) com rubrica explícita; validar o juiz contra notas humanas em
  uma amostra.
- Toda mudança de prompt/chunking/modelo → rodar suíte → comparar com a versão anterior.
- Painel: custo por conversa, latência, cache hit rate, falhas de ferramenta.

---

## 8. Decisões registradas

| Decisão | Escolha | Alternativa | Por quê |
|---|---|---|---|
| Banco vetorial | **pgvector** | ChromaDB | Os dados relacionais já exigem Postgres; exclusão e isolamento na mesma transação; busca híbrida (vetor + full-text) num SQL só; um serviço a menos. Chroma fica para notebooks de estudo. Interface `VectorStore` permite trocar e **comparar** depois. |
| Loop do agente | Escrito à mão (Messages API) | Framework / serviço gerenciado | Objetivo é aprender e saber explicar |
| Provedores de LLM | Um adaptador por provedor atrás de `LLMClient`, o da OpenAI escrito à mão | Framework de agentes | As diferenças entre provedores são o aprendizado. LiteLLM pode entrar depois como mais um adaptador |
| Chave do LLM | De cada usuário, cadastrada nas configurações | Uma chave da plataforma | Cada um paga o que usa e escolhe o provedor |
| Linguagem backend | Python | Node | Ecossistema de IA |
| Canal | Abstração `Channel` desde o início | Acoplar ao web chat | WhatsApp vira só um adaptador |

---

## 9. Roteiro em fases

Cada fase termina com algo demonstrável **e um post no LinkedIn**.

| Fase | Entrega | Aprendizado | Post |
|---|---|---|---|
| **0. Base** | Repo, Docker Compose, FastAPI + Next.js, Postgres, CI | Estrutura de projeto | "Começando um projeto público de AI Engineering" |
| **1. Agente simples** | CRUD de agente + chat com streaming + versões | Messages API, streaming, system prompt | Como um chat com LLM funciona por dentro |
| **1.5. Usuários e provedores** | Login, isolamento por usuário, tela de configurações com chave própria, adaptadores OpenAI e Gemini, escolha de provedor e modelo no agente | Autenticação, criptografia de segredos, diferenças entre APIs de LLM | Um agente, três provedores: o que muda entre Claude, ChatGPT e Gemini |
| **2. RAG** | Upload, chunking, embeddings, busca híbrida, citações | RAG de ponta a ponta | Chunking: o que mudou na qualidade |
| **3. Ferramentas** | Cadastro de API (com o cofre da Fase 1.5), loop de tool use, import OpenAPI | Tool use e segurança | Como o agente decide chamar uma API (e por que ele nunca vê a chave) |
| **4. Evals** | Suíte por agente, juiz, comparação entre versões e entre provedores | Avaliação de LLM | "Mudei o prompt e a precisão foi de X% para Y%" |
| **5. Segurança** | Testes de prompt injection, SSRF, isolamento | Ameaças em apps de LLM | Ataquei meu próprio agente: o que aconteceu |
| **6. Observabilidade e custo** | Painel, cache de prompt, modelo barato onde dá | Custo × qualidade | Reduzi o custo por conversa em Z% |
| **7. Assistente de prompt + widget** | Prompt guiado, widget embutível, demo pública | UX para leigos | Vídeo: criando um agente em 90 segundos |
| **8. (Futuro) WhatsApp** | Adaptador de canal | Integrações | — |

### Etapas da Fase 1

| Etapa | Entrega | Status |
|---|---|---|
| 01 a 05 | Tabelas, API de agentes, chamada ao Claude, conversas e streaming | ✅ |
| 06 | Telas de agentes | ✅ |
| 07 | Playground | ✅ |
| 08 | Versões na interface: histórico, comparação e restauração | ✅ |
| 09 | **Layout moderno**: identidade visual, navegação, tema claro e escuro, chat com texto formatado | ✅ |
| 10 | **Página de conversas**: reabrir e continuar conversas antigas com cada agente | ✅ |
| 11 | Fechamento: revisão e post | ✅ |

O layout vem depois das versões para redesenhar de uma vez todas as telas da fase.

### Etapas da Fase 1.5

| Etapa | Entrega | Status |
|---|---|---|
| 01 | Contas e sessões, no backend | ✅ |
| 02 | Isolamento: cada usuário só vê o que é seu | ✅ |
| 03 | Telas de entrar, criar conta e sair | ✅ |
| 04 | Cofre: chaves criptografadas no banco | ✅ |
| 05 | Configurações: cadastrar, testar e remover chaves | ✅ |
| 06 | Adaptador da OpenAI | ✅ |
| 07 | Adaptador do Gemini | ✅ |
| 08 | Escolha de provedor e modelo no agente | ✅ |
| 09 | Fechamento: revisão e post | ✅ |

### Etapas da Fase 2

| Etapa | Entrega | Status |
|---|---|---|
| 01 | Envio de documentos: tabela, API e limites | ✅ |
| 02 | Extração de texto de PDF, DOCX, TXT e MD | ✅ |
| 03 | Divisão em trechos (*chunking*) | ✅ |
| 04 | Embeddings, com um teste em português para escolher o modelo | ✅ |
| 05 | Processamento em segundo plano, com status | ✅ |
| 06 | Busca híbrida: por significado e por palavra | ✅ |
| 07 | Medição da busca com perguntas de resposta conhecida | ✅ |
| 08 | Resposta com base nos trechos, com citações | ✅ |
| 09 | Telas: base de conhecimento e citações clicáveis | ✅ |
| 10 | OCR: ler PDFs escaneados e fotos de documentos (JPG e PNG) | ✅ |
| 11 | Fechamento: revisão e post | ✅ |

Decisões aprovadas em 23/12/2026: embeddings locais, fila no Postgres, citações em formato próprio e importação de
URL só na Fase 3.

O OCR foi incluído a pedido em 23/12/2026. Ele vem depois do processamento em segundo plano (05), porque é lento, e
da medição da busca (07), para comparar a qualidade com a de um texto digital. A escolha
está na ADR 014.

### Etapas da Fase 3

| Etapa | Entrega | Status |
|---|---|---|
| 01 | API de demonstração: uma pousada fictícia, com disponibilidade e reservas | ✅ |
| 02 | Cadastro de ferramentas: tabela, API e token no cofre | ✅ |
| 03 | Executor de chamadas, com proteção contra SSRF, tempo e tamanho máximos | ⏳ |
| 04 | Ciclo do agente com Claude: pedir, executar, devolver, repetir | ⏳ |
| 05 | O mesmo ciclo com ChatGPT e Gemini | ⏳ |
| 06 | Telas: cadastrar uma ferramenta e testar a chamada | ⏳ |
| 07 | Chat: mostrar a ferramenta usada, os dados enviados e as falhas | ⏳ |
| 08 | Confirmação antes de ações que alteram dados | ⏳ |
| 09 | Importar OpenAPI | ⏳ |
| 10 | Importar uma página da web como documento | ⏳ |
| 11 | Fechamento: revisão e post | ⏳ |

Decisões aprovadas em 29/12/2026:

1. **Só consultas (GET) até a etapa 08.** Ações que alteram dados chegam junto com o botão de confirmar.
2. **Endereço fixo no cadastro.** O modelo preenche só os parâmetros e não escolhe para onde a chamada vai.
3. **Endereços internos bloqueados.** A única exceção é a API de demonstração, e só em desenvolvimento.
4. **Até 5 rodadas de ferramentas por resposta.** Cada rodada é mais uma chamada paga na chave do usuário.
5. **Ferramentas ligadas ao agente, fora das versões**, como os documentos. Restaurar uma versão antiga não traz de
   volta as ferramentas da época.

Ficam de fora: servidores MCP e login OAuth em APIs. Testar ataques ao agente é a Fase 5.

---

## 10. Agentes de demonstração
1. **Concierge de hospedagem** — PDF de regras da casa + API fictícia de disponibilidade/reserva.
2. **Suporte de facilities** — manual de procedimentos + API de abertura de chamado.
3. **FAQ de produto** — documentação pública de algum software open source.

(Uma pequena API fake em FastAPI dentro do repo serve de alvo para as ferramentas.)

---

## 11. Estrutura de pastas proposta

```
agent-studio/
├── PLANO.md
├── README.md
├── docker-compose.yml
├── backend/
│   ├── app/
│   │   ├── api/            # rotas FastAPI
│   │   ├── agents/         # runtime, montagem de contexto, tool loop
│   │   ├── retrieval/      # chunking, embeddings, VectorStore, busca híbrida
│   │   ├── tools/          # executor HTTP, cofre, import OpenAPI
│   │   ├── channels/       # base Channel, web, (whatsapp)
│   │   ├── evals/          # casos, juiz, runner
│   │   ├── models/         # SQLAlchemy
│   │   └── workers/        # ingestão
│   ├── migrations/
│   └── tests/
├── frontend/
│   └── (Next.js)
├── demo-apis/              # API fake para os agentes de demonstração
└── docs/
    ├── arquitetura.md
    └── decisoes/           # ADRs curtas
```

---

## 12. Riscos e cuidados
- **Escopo crescer demais** → cada fase precisa terminar demonstrável antes da próxima.
- **Custo de API na demo pública** → rate limit, limite de custo por conversa, Haiku onde der.
- **Qualidade de RAG difícil de medir** → evals desde a fase 2, não só na 4.
- **Segredos** → nunca commitar `.env`; chaves dos usuários criptografadas.

---

## 13. Próximos passos
1. Criar o repositório no GitHub (público) e o README inicial.
2. Fase 0: Docker Compose com Postgres + pgvector, FastAPI e Next.js "hello world".
3. Escolher embeddings (Voyage × local) com um teste rápido em notebook.
4. Fase 1.
5. Fase 1.5 (usuários, provedores e chaves), antes do RAG: a demo pública e o custo por usuário
   dependem dela.
