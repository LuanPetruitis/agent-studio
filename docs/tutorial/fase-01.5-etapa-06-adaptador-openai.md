# Fase 1.5 · Etapa 06 — O adaptador da OpenAI

## 1. Objetivo

Ensinar o backend a conversar com os modelos do ChatGPT, sem que o resto do sistema perceba a diferença.

**O que você vai aprender:** o padrão *adapter*, o que muda entre a API da Anthropic e a da OpenAI, como o
cache de prompt muda a conta e por que uma abstração só se prova com o segundo caso.

---

## 2. Conceitos

### 2.1 Adaptador

Cada provedor fala um "idioma": nomes de campos, eventos, erros e contagem de tokens próprios. O adaptador
traduz esse idioma para o nosso, definido em `app/llm/base.py`:

```
conversa → LLMRequest → [adaptador] → API do provedor
tela     ← LLMStarted, TextDelta, LLMResponse ← [adaptador] ← eventos do provedor
```

O serviço de conversas não importa nenhum SDK. É por isso que ele não mudou nesta etapa.

### 2.2 O que muda entre os dois

| | Claude (Messages API) | ChatGPT (Responses API) |
|---|---|---|
| System prompt | campo `system` | mensagem com papel `developer` |
| Limite de saída | `max_tokens` | `max_output_tokens` |
| Esforço | `output_config.effort` | `reasoning.effort` |
| Fim da resposta | `stop_reason` | `status` e `incomplete_details` |
| Recusa | `stop_reason: refusal` | um trecho do tipo `refusal`, ou `content_filter` |
| Tokens de entrada | no começo | **só no fim** |
| Cache de prompt | só quando se pede | **automático** |
| Guarda a conversa | não é preciso desligar nada aqui | **sim, por padrão** (`store`) |
| Sem crédito | 402, ou 429 com código próprio | 429, igual a "rápido demais" |

A OpenAI também tem a Chat Completions, mais antiga. Escolhemos a Responses porque é a que recebe os recursos
novos, e as ferramentas da Fase 3 vão precisar deles.

### 2.3 A abstração tinha um pedaço do Claude

`LLMStarted` exigia o número de tokens de entrada, porque o Claude informa isso no começo. A OpenAI só informa
no fim. Se a pessoa clica em "Parar", o número **nunca chega**, e o banco recusaria salvar a mensagem.

Com um provedor só, isso parecia uma verdade universal. É a regra prática: **uma interface com uma única
implementação ainda é um palpite.**

### 2.4 Cache de prompt muda o preço

Em cada mensagem reenviamos a conversa inteira. A OpenAI guarda o começo repetido, a partir de 1.024 tokens, e
cobra três tarifas diferentes na entrada. No `gpt-6.2-sol`, por milhão de tokens:

| Token de entrada | Preço |
|---|---|
| novo | US$ 2,00 |
| gravado no cache | US$ 2,50 |
| lido do cache | US$ 0,10 |

Os três são **partes** do total de entrada, não acréscimos. Somar em cima cobraria duas vezes.

---

## 3. Passo a passo

### 3.1 O pedido: `app/llm/openai_client.py`

```python
async with await self._client.responses.create(
    model=request.model,
    input=build_input(request),
    reasoning={"effort": request.effort},
    max_output_tokens=request.max_tokens,
    store=False,
    stream=True,
) as stream:
```

- `store=False`: por padrão, a OpenAI guarda a resposta por pelo menos 30 dias, para continuar a conversa
  depois. Como enviamos o histórico inteiro, não precisamos disso. Ela ainda pode manter registros de
  segurança por até 30 dias.
- `async with`: se a pessoa sair, a conexão fecha e o modelo para de escrever.

### 3.2 O system prompt vai como primeira mensagem

Existe um campo `instructions`, mais óbvio. A documentação avisa que ele é cobrado **sem desconto** em todo
pedido. Como mensagem `developer` no início, o mesmo texto entra no cache.

### 3.3 Só o texto da resposta

O modelo também produz raciocínio e, às vezes, notas de progresso (`phase: "commentary"`). Nenhum dos dois é a
resposta, então o adaptador ignora ambos.

### 3.4 Traduzir erros

```python
if exc.code in NO_CREDIT_CODES or exc.type == "insufficient_quota":
    return LLMRejectedError()
```
Sem isso, uma conta sem crédito veria "tente de novo em instantes" para sempre.

Um erro também pode chegar **no meio** da resposta, com o status 200 já enviado. Aí só existe um código, e há
três formatos possíveis: `response.failed`, `error` e um que o próprio SDK transforma em exceção.

O log guarda status, código e número do pedido, **nunca a mensagem**: a OpenAI repete parte da chave nela.

### 3.5 Paciência com o raciocínio

O limite de silêncio é de 5 minutos, contra 1 minuto no Claude, que envia sinais enquanto pensa. Na
documentação da OpenAI não encontramos nada equivalente, então preferimos esperar.

### 3.6 O banco aceita "não sei": migration `0008`

Os tokens de entrada só podem faltar em resposta **interrompida**. Nas demais continuam obrigatórios. Gravar
zero seria pior: pareceria uma contagem de verdade e estragaria qualquer soma.

### 3.7 Preços: `app/llm/pricing.py`

Entraram `gpt-6.3-astra`, `gpt-6.2-sol` e `gpt-6-luna`, com cache e a tarifa maior acima de 272 mil tokens. Se
a conta usar uma linha mais rápida ou mais barata, o preço é outro: mostramos "custo desconhecido".

---

## 4. Como testar

```bash
make check
```
Esperado: **317 testes no backend** e **130 no frontend**.

Os testes usam o SDK verdadeiro com a rede simulada. Fizemos também um pedido real com uma chave inventada: a
OpenAI respondeu 401, e o adaptador traduziu certo.

**Limites atuais:** uma resposta real do ChatGPT ainda não foi testada, porque exige uma chave com crédito. E a
tela ainda não oferece esses modelos: a escolha chega na Etapa 08.

---

## 5. Erros comuns / armadilhas

- **Copiar o adaptador e trocar os nomes.** As diferenças perigosas são de comportamento, não de nome.
- **Tratar todo 429 como "tente de novo".** Falta de crédito não passa com o tempo.
- **Esquecer o `store`.** O padrão guarda a conversa do seu usuário em outro lugar.
- **Ignorar o cache no custo.** O valor mostrado fica errado, e o erro cresce com a conversa.
- **Limite de saída baixo.** O raciocínio conta no limite e pode gastar tudo antes da primeira palavra.
- **Confiar em preços de memória.** Eles mudam. Anote a fonte e a data ao lado do número.

---

## 6. Perguntas de entrevista

**1. Como suportar vários provedores de LLM sem espalhar `if` pelo código?**
Uma interface própria e um adaptador por provedor. Só o adaptador conhece o SDK.

**2. Como saber se a abstração é boa?**
Implementando um segundo caso bem diferente. O que precisar mudar na interface era detalhe do primeiro.

**3. O que é cache de prompt e quando ajuda?**
O provedor reaproveita o começo repetido do prompt. Ajuda em conversas longas e system prompts grandes. O que
é fixo vai no início, porque qualquer mudança invalida o que vem depois.

**4. Um 429 deve ser repetido?**
Depende do código: limite de velocidade sim, com espera; falta de crédito não.

**5. Por que não usar uma biblioteca pronta que unifica tudo?**
É uma boa opção em produção. O preço é depender dela para recursos novos e para o tratamento de erros. Aqui, o
objetivo é entender as diferenças.

---

## 7. Para ir além

- Compare a Responses com a Chat Completions na
  [documentação de migração](https://developers.openai.com/api/docs/guides/migrate-to-responses).
- Leia o [guia de cache de prompt](https://developers.openai.com/api/docs/guides/prompt-caching) e calcule
  quanto economiza uma conversa de 20 mensagens.
- Antes da Etapa 07, tente prever onde o Gemini vai forçar outra mudança na interface.
