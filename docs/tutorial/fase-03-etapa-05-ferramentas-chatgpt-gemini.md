# Fase 3 · Etapa 05 — O mesmo ciclo com ChatGPT e Gemini

## 1. Objetivo

Fazer agentes com modelos da OpenAI e do Google usarem ferramentas, com o **mesmo laço** da etapa 04.

**O que você vai aprender:** onde os provedores realmente diferem, como remontar uma resposta que chega em pedaços e como lidar com o
que a documentação não diz.

---

## 2. Conceitos

### 2.1 A ideia é a mesma, o formato não

| | Claude | ChatGPT | Gemini |
|---|---|---|---|
| Descrição da ferramenta | `input_schema` | `parameters` | `parameters` |
| Pedido do modelo | `tool_use` | `function_call` | `function_call` |
| Valores | objeto pronto | texto JSON | texto JSON em pedaços |
| Resultado | `tool_result` | `function_call_output` | `function_result` |
| Marcar uma falha | `is_error` | **não existe** | `is_error` |
| Como sei que ele espera | `stop_reason: tool_use` | há `function_call` na resposta | `status: requires_action` |
| Proibir na última rodada | `tool_choice: none` | `tool_choice: none` | dentro de `generation_config` |

Essa tabela é o trabalho do **adaptador**. O laço não conhece nenhuma dessas palavras.

### 2.2 Quem guarda a conversa

OpenAI e Google podem guardar a conversa e receber só a novidade. Nós usamos `store=False` e reenviamos tudo: a conversa do usuário
fica só no nosso banco. O preço é devolver o raciocínio criptografado nós mesmos.

### 2.3 Modo estrito

A OpenAI tem um modo que garante valores no formato certo. Ele exige que **todos** os parâmetros sejam obrigatórios, e os opcionais
teriam de aceitar `null`. Preferimos `strict: false`, porque o executor já confere tudo antes de chamar. A conferência precisa existir
de qualquer forma: o formato pode estar certo e o valor não fazer sentido.

---

## 3. Passo a passo

### 3.1 Ler o que o modelo escreveu (`parse_arguments`, em `app/llm/base.py`)

ChatGPT e Gemini mandam os valores como **texto**, que pode vir quebrado. A função nunca falha. Se o texto não for um objeto JSON,
ela devolve `{"not_a_json_object": "..."}`. Nenhuma ferramenta tem esse parâmetro. Então o executor recusa a chamada e explica o motivo ao
modelo, que pode corrigir.

Ela também recusa o que o Python lê, mas não consegue enviar: `NaN`, infinito (`1e999`) e meio emoji.

### 3.2 ChatGPT (`app/llm/openai_client.py`)

- Cada item pronto chega em `response.output_item.done`. É dali que tiramos o turno, porque só ali o raciocínio criptografado
  com certeza está completo.
- Como não existe campo para falha, o texto começa com `[The call failed.]`.

### 3.3 Gemini (`TurnBuilder`, em `app/llm/gemini_client.py`)

O Google exige os passos de volta como vieram, mas a resposta em pedaços **nunca traz os passos prontos**. O `TurnBuilder` remonta:

```
step.start   {"type": "thought", "signature": ""}
step.delta   {"type": "thought_signature", "signature": "abc"}     → junta a assinatura
step.start   {"type": "function_call", "name": "rooms", "signature": "xyz"}
step.delta   {"type": "arguments_delta", "arguments": "{\"day\": "} → junta o texto
step.delta   {"type": "arguments_delta", "arguments": "\"...\"}"}
```

Repare na `signature` do pedido. Ela **não está no esquema oficial**, só aparece num exemplo. Por isso copiamos o passo inteiro, e não
apenas os campos que conhecemos.

### 3.4 O que mudou no laço

Uma correção. Claude informa os tokens de entrada no começo; os outros, só no fim. Se a pessoa parasse na segunda rodada, o total
mostraria só a primeira. Agora fica "desconhecido", que é a verdade.

---

## 4. Como testar

```bash
cd backend && uv run pytest tests/unit/test_openai_client.py tests/unit/test_gemini_client.py
```

Para usar de verdade, siga a seção 4 da [etapa 04](fase-03-etapa-04-ciclo-do-agente.md), escolhendo um modelo da OpenAI ou do Google
e cadastrando a chave dele.

---

## 5. Erros comuns / armadilhas

- **Copiar só os campos conhecidos.** Um campo novo do provedor se perderia em silêncio, e o erro apareceria longe da causa.
- **Confundir `id` com `call_id`.** Na OpenAI, o pedido tem os dois. O resultado usa `call_id`.
- **Confiar no JSON do modelo.** Trate texto quebrado como resposta errada, não como falha do sistema.
- **Tentar um formato único para todos.** O raciocínio de um provedor não serve para outro. Por isso `turn` é opaco.
- **Achar que simulador prova tudo.** Nossos testes usam o SDK real e servidores simulados a partir da documentação. Só uma chave real confirma
  o que ela não diz, como quais partes do JSON Schema o Gemini aceita.

---

## 6. Perguntas de entrevista

**Como trocar de provedor sem reescrever o agente?**
Com um vocabulário próprio e um adaptador por provedor. A lógica do laço depende só do vocabulário.

**O que é uma assinatura de raciocínio?**
É o raciocínio criptografado ou o comprovante dele. O provedor usa para continuar de onde parou. Devolvemos sem alterar.

**Modo estrito dispensa validação?**
Não. Ele garante o formato, não o sentido. Uma data pode ser válida e a saída vir antes da entrada.

**Como montar valores que chegam em streaming?**
Juntando os pedaços por índice e lendo o JSON só quando a resposta termina. Um JSON pela metade não deve ser executado.

---

## 7. Para ir além

- Compare os guias: [OpenAI](https://developers.openai.com/api/docs/guides/function-calling) e
  [Gemini](https://ai.google.dev/gemini-api/docs/function-calling).
- Faça a mesma pergunta aos três e compare quantas chamadas cada um faz.
- Pense: o que mudaria em `TurnBuilder` se um passo novo aparecesse amanhã?
