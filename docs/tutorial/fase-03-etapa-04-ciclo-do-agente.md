# Fase 3 · Etapa 04 — O ciclo do agente

## 1. Objetivo

Ligar o modelo ao executor da etapa 03. Agora o agente decide sozinho quando consultar uma API, lê o resultado e responde.

**O que você vai aprender:** o que separa um chatbot de um agente, por que o modelo nunca executa nada, e como impedir que o laço
rode (e cobre) para sempre.

Aqui só com modelos Claude. ChatGPT e Gemini entram na [etapa 05](fase-03-etapa-05-ferramentas-chatgpt-gemini.md), e a tela que mostra as chamadas na etapa 07.

---

## 2. Conceitos

### 2.1 Um agente é um laço

```
pergunta ──> modelo ──> "quero check_availability(10/01, 12/01)"
                ▲                        │
                │                        ▼
             resultado <──── o NOSSO código chama a API
                │
                └──> modelo ──> "Temos dois quartos livres."
```

O modelo só **escreve** o pedido. Quem confere, coloca o token e chama é o nosso código. Por isso ele nunca vê o endereço nem a chave.

### 2.2 O modelo não tem memória entre os pedidos

Cada volta do laço é um pedido novo, com **tudo** o que veio antes:

| Pedido | O que vai |
|---|---|
| 1 | instruções, ferramentas, pergunta |
| 2 | o mesmo + o que o modelo escreveu + resultado 1 |
| 3 | o mesmo + o que o modelo escreveu + resultado 2 |

É por isso que o custo cresce a cada rodada, e que existe um limite. Num teste com um modelo simulado que nunca para, em que cada
pedido tem 100 tokens a mais que o anterior, os seis pedidos somaram 2.100 tokens de entrada. O primeiro, sozinho, tinha 100.

### 2.3 O raciocínio volta criptografado

Os modelos novos pensam antes de pedir uma ferramenta. Esse raciocínio chega criptografado e precisa voltar **igual**, para o modelo
continuar de onde parou. Ele também fica preso ao que veio antes: se mudarmos as instruções ou a lista de ferramentas no meio, a API
pode recusar o pedido. A regra que resolve tudo: **só acrescentar no fim**.

### 2.4 Por que o modelo parou?

| `stop_reason` | Significa | O que fazemos |
|---|---|---|
| `end_turn` | terminou | mostramos a resposta |
| `tool_use` | está esperando ferramentas | executamos e continuamos |
| `max_tokens` | acabou o espaço | **não** executamos: o pedido pode estar pela metade |
| `refusal` | se recusou | descartamos o texto |

---

## 3. Passo a passo

### 3.1 O vocabulário comum (`app/llm/base.py`)

- `ToolCall`: o que o modelo pede (`id`, nome e valores).
- `ToolAnswer`: o nosso resultado, ligado ao pedido pelo `id`.
- `ToolRound`: uma volta completa. O campo `turn` guarda o que o modelo escreveu, no formato do provedor. Só o adaptador pode abrir.

### 3.2 O tradutor do Claude (`app/llm/anthropic_client.py`)

`build_messages` acrescenta duas mensagens por volta: a do modelo, intacta, e a nossa, com um `tool_result` para **cada** pedido.

`to_send_back` trata um caso raro. Se o primeiro modelo se recusar no meio, outro assume. Os pedidos do primeiro ficam abandonados:
não podem ser executados nem devolvidos.

### 3.3 O laço (`app/services/agent_loop.py`)

```python
while True:
    last = len(request.rounds) >= MAX_ROUNDS
    ...                                       # escreve na tela enquanto o modelo escreve
    if last or not response.calls:
        return                                # respondeu
    results = await _run_all(run, response.calls)
    request = replace(request, rounds=[*request.rounds, ToolRound(...)])
```

- **Chamadas da mesma rodada rodam juntas.** Se uma dependesse da outra, o modelo pediria uma de cada vez.
- **Falha volta como falha** (`is_error`). O modelo lê o motivo e pode corrigir.
- **Depois da quinta rodada**, as ferramentas continuam na lista, mas com `tool_choice: none`. O aviso vai *dentro* do último
  resultado, porque um texto solto depois dele costuma fazer o modelo encerrar sem responder.
- **Tokens e custo são somados.** Se uma parte do custo é desconhecida, o total também é: um número menor seria mentira.

### 3.4 As instruções (`app/services/prompt.py`)

`TOOLS_RULES` só entra quando há ferramentas. Pede para não inventar dados, perguntar o que falta e tratar resultados como dados, não
como ordens.

A data de hoje vai junto da **pergunta**, e não nas instruções. Sem ela, "amanhã" não significa nada para o modelo. Nas instruções,
ela mudaria todo dia uma parte que deve ficar igual.

### 3.5 A conversa (`app/services/conversations.py`)

`prepare_tools` lê as ferramentas ligadas **deste agente** e abre os tokens. Depois a conexão com o banco é devolvida, porque o laço
pode durar minutos. Cada chamada terminada é guardada em `messages.tool_calls` (migration `0019`).

O navegador recebe um evento novo, `tool`, com o nome da ferramenta. A tela atual ignora eventos que não conhece.

---

## 4. Como testar

```bash
make up
```

```bash
cd backend && uv run pytest tests/unit/test_agent_loop.py tests/integration/test_agent_tools.py
```

Para ver com o modelo de verdade, você precisa de uma chave da Anthropic em **Configurações** e de uma ferramenta cadastrada. A tela de
cadastro chega na etapa 06. Até lá, use `http://localhost:8000/docs`, com a API da pousada (`http://demo-apis:8000`, token
`demo-token`), e pergunte no chat: *"Tem quarto livre de 10 a 12 de janeiro para duas pessoas?"*

---

## 5. Erros comuns / armadilhas

- **Limpar a resposta do modelo antes de devolver.** Tirar o raciocínio "vazio" parece inofensivo, mas quebra a continuação.
- **Tirar as ferramentas na última rodada.** Muda o começo do pedido. Proíba o uso, sem apagar a lista.
- **Esquecer um resultado.** Todo pedido precisa de um `tool_result`, mesmo os que você se recusou a executar.
- **Executar com `max_tokens`.** Os valores podem estar cortados: "10" em vez de "100".
- **Demorar para entregar a resposta final.** Nossa primeira versão esperava a conexão com o provedor fechar. Quem saísse da página
  nesse instante teria uma resposta completa gravada como "interrompida". Um teste da Fase 1 pegou o erro.
- **Testar com um agente só.** Ao tirar de propósito o filtro "deste agente", nenhum teste falhou. Faltava um segundo agente no teste.

---

## 6. Perguntas de entrevista

**O que diferencia um agente de uma chamada simples a um LLM?**
O laço. O modelo escolhe o próximo passo com base no resultado do anterior, até decidir que terminou.

**O modelo executa a ferramenta?**
Não. Ele escreve um pedido estruturado. O código da aplicação valida, autoriza e executa, e é ali que ficam as regras de segurança.

**Como você evita que um agente rode para sempre?**
Com limite de rodadas, de chamadas por rodada e de tempo. No fim, obrigando uma resposta com o que ele já tem.

**O que fazer quando a ferramenta falha?**
Devolver o erro ao modelo, com uma mensagem que ajude a corrigir. Lançar uma exceção perderia a resposta inteira.

**Por que o custo de um agente cresce mais que o número de passos?**
Porque cada passo reenvia todo o contexto anterior. O cache de prompt reduz isso, desde que o começo do pedido não mude.

---

## 7. Para ir além

- Leia [Handle tool calls](https://platform.claude.com/docs/en/agents-and-tools/tool-use/handle-tool-calls) e
  [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents).
- Mude `MAX_ROUNDS` para 1 e veja quais testes falham.
- Pense: como você pediria a confirmação da pessoa no meio do laço? É o assunto da etapa 08.
- Decisão registrada em [ADR 017](../decisoes/017-ciclo-do-agente-proprio.md).
