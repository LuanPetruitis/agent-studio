# Fase 1 · Etapa 03 — Primeira chamada ao Claude

> A Etapa 04 trocou a rota `/reply`, o `services/chat.py` e o `test_chat_api.py` deste capítulo pelas
> versões com memória. Para rodar o código como descrito aqui, use o commit `7ed614a`.

## 1. Objetivo

Fazer um agente responder: transformar a configuração em prompt, chamar o modelo e devolver o texto
com os tokens gastos.

**O que você vai aprender:** a Messages API, system prompt, tokens, `stop_reason`, os tipos de erro de
um LLM e como testar tudo isso sem gastar.

---

## 2. Conceitos

### 2.1 A Messages API

Conversar com o Claude é fazer uma requisição HTTP:

| Campo | Papel |
|---|---|
| `model` | Qual modelo responde |
| `system` | Instruções do dono do agente, lidas antes da conversa |
| `messages` | A conversa, alternando `user` e `assistant` |
| `max_tokens` | Limite do que pode ser gerado |
| `output_config.effort` | Quanto o modelo se esforça para raciocinar |

O modelo **não tem memória**. Cada requisição começa do zero e só sabe o que foi enviado nela. Nesta
etapa o agente esquece tudo entre as mensagens; a Etapa 04 resolve isso.

### 2.2 Tokens

O modelo lê e escreve em **tokens**, pedaços de palavras. A cobrança é por token, com preços
diferentes para entrada e saída:

```
custo = tokens de entrada × preço de entrada + tokens de saída × preço de saída
```

O raciocínio interno do modelo **também conta como saída**, mesmo sem aparecer para o usuário. Por
isso `max_tokens` precisa de folga: num limite apertado, o raciocínio pode consumir tudo e sobrar
pouco ou nada para a resposta.

### 2.3 `stop_reason`: por que o modelo parou

Uma resposta HTTP 200 não garante uma resposta completa. Reduzimos os motivos a três resultados:

| `stop_reason` | Nosso `outcome` | Significado |
|---|---|---|
| `end_turn` | `complete` | Terminou normalmente |
| `max_tokens`, `model_context_window_exceeded` | `truncated` | Foi cortada |
| `refusal` | `refused` | Os filtros de segurança recusaram |

**Uma recusa é uma resposta, não um erro.** No Opus e no Sonnet, pedimos à API que tente de novo em
outro modelo quando isso acontecer (`fallbacks="default"`, recurso ainda em beta). Se outro modelo
responder, o campo `model` diz qual foi.

### 2.4 Dois tipos de erro

| | Temporário | Permanente |
|---|---|---|
| Exemplos | sobrecarga, limite de requisições, rede | chave inválida, sem saldo, pedido inválido |
| Repetir ajuda? | sim | não |
| Nossa exceção | `LLMUnavailableError` | `LLMRejectedError` |
| Resposta da nossa API | 503, "tente em instantes" | 502 |

O código de status não basta. Um 429 costuma ser temporário, mas também aparece quando o limite de
gasto do mês acabou, e aí repetir é inútil. O SDK distingue os dois com uma exceção própria.

O SDK já repete falhas temporárias duas vezes, com esperas crescentes. Não escreva outro laço por cima.

---

## 3. Passo a passo

### 3.1 `app/llm/base.py`: a nossa interface

```python
class LLMClient(Protocol):
    async def complete(self, request: LLMRequest) -> LLMResponse: ...
```
Um `Protocol` descreve o formato: qualquer classe com esse método serve, sem herança. Temos três:

| Classe | Quando |
|---|---|
| `AnthropicLLM` | uso real |
| `UnconfiguredLLM` | sem chave: só o chat fica indisponível |
| `FakeLLM` | testes |

Nada aqui importa o SDK. Se ele mudar, só um arquivo muda.

### 3.2 `app/llm/anthropic_client.py`: o tradutor

```python
async with self._client.beta.messages.stream(...) as stream:
    message = await stream.get_final_message()
```
**Por que streaming, se devolvemos o texto inteiro?** Uma resposta longa pode levar minutos, e uma
conexão parada tende a ser derrubada. O SDK Python recusa pedidos acima de uns 21 mil tokens sem
streaming, e nossos agentes vão até 64 mil. A Etapa 05 leva o streaming até o usuário.

```python
text = "".join(block.text for block in message.content if block.type == "text")
```
A resposta é uma **lista de blocos**, e o primeiro costuma ser de raciocínio. Ler `content[0].text` é
um erro clássico.

Numa recusa, o texto parcial é descartado: seria meia frase sem sentido para o usuário.

O log registra status, id da requisição e mensagem de erro, nunca a conversa.

### 3.3 `app/services/prompt.py`: da tela para o prompt

```
You are Bia, a virtual assistant.

<goal> ... </goal>
<tone> ... </tone>
<language> ... </language>
<instructions> o prompt escrito pelo usuário </instructions>
```
- As marcações separam as partes, para o modelo não confundir o tom com uma instrução.
- Campo vazio não gera seção.
- **Mesma configuração, mesmo texto.** Uma data ou valor aleatório no início impediria o cache de
  prompt, que veremos mais adiante.

### 3.4 `app/services/chat.py`: a ordem importa

```python
agent, version = await get_agent(session, workspace_id, agent_id)
...
await session.close()
response = await llm.complete(...)
```
A conexão com o banco é devolvida **antes** da parte lenta. O pool empresta no máximo 15 conexões. Se
cada chat segurasse uma por um minuto, 15 conversas simultâneas parariam a API inteira.

Agente arquivado responde 409, para não gastar dinheiro.

### 3.5 A chave da API

- `SecretStr`: imprimir as configurações mostra `**********`.
- É opcional: sem ela, o resto do sistema funciona.
- No `docker-compose.yml`, só o `backend` a recebe. O serviço de migrations e o frontend não precisam.

### 3.6 Testes que nunca gastam

```python
monkeypatch.setenv("ANTHROPIC_API_KEY", "")
```
Esta linha no `conftest.py` vale para **todos** os testes e se sobrepõe ao `.env`. Sem ela, os testes
passariam a usar a sua chave no dia em que você a criasse.

São dois níveis:

| Nível | O que é falso | O que prova |
|---|---|---|
| `test_anthropic_client.py` | só a rede | que falamos a língua do SDK: pedido, blocos, erros |
| `test_chat_api.py` | o LLM inteiro | que a rota usa a configuração certa do agente |

---

## 4. Como testar

```bash
make check-backend
```
Esperado: **104 testes passando**, sem usar a internet.

> Desde a Etapa 08 da Fase 1.5, a chave é cadastrada na tela **Configurações**, e não mais no `.env`.

Para conversar de verdade:

1. Crie uma chave em <https://platform.claude.com> e defina um limite de gasto baixo.
2. Coloque-a no `.env`, na linha `ANTHROPIC_API_KEY=`.
3. Suba o projeto com `make up` e abra <http://localhost:8000/docs>.
4. Crie um agente com o modelo `claude-haiku-5-5`, o mais barato, e use `POST /agents/{id}/reply`.

Sem a chave, a mesma rota responde 503 e explica o motivo.

Sete defeitos injetados: seis pegos pelos testes. O sétimo, remover o tratamento de conexão derrubada,
não quebrou nada, porque o SDK já fazia aquele trabalho. O código redundante saiu, e o teste ficou.

---

## 5. Erros comuns / armadilhas

- **Ler `content[0].text`.** O primeiro bloco pode ser raciocínio.
- **Ignorar `stop_reason`.** O usuário recebe uma resposta cortada sem aviso.
- **`max_tokens` apertado.** O raciocínio usa o mesmo limite.
- **Chave no frontend.** Tudo que vai ao navegador é público. A chamada passa sempre pelo backend.
- **Usar parâmetros de tutoriais antigos.** `temperature`, por exemplo, causa erro 400 nos modelos
  atuais. Consulte a documentação.
- **Repetir todo erro.** Chave inválida continua inválida na décima tentativa.

---

## 6. Perguntas de entrevista

**1. Como um LLM "lembra" da conversa?**
Não lembra. A aplicação reenvia o histórico em cada requisição, por isso conversas longas custam mais.

**2. Qual a diferença entre `system` e `user`?**
O `system` traz as instruções de quem criou a aplicação, com mais autoridade. O `user` traz o que a
pessoa digitou, que não é confiável.

**3. Como testar código que depende de um LLM?**
O código em volta, com um LLM falso, de forma determinística. A qualidade das respostas se mede à
parte, com evals.

**4. Por que não segurar a conexão do banco durante a chamada?**
A chamada leva segundos ou minutos e o pool é pequeno. Conexões paradas esgotam o pool e derrubam
rotas que nem usam o LLM.

**5. Como você trata falhas do provedor?**
Separo temporárias de permanentes. Repito só as temporárias, com espera crescente e limite. Ao usuário
mostro uma mensagem genérica; o detalhe vai para o log, com o id da requisição.

---

## 7. Para ir além

- Leia [Stop reasons](https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons) e
  [Errors](https://platform.claude.com/docs/en/api/errors) na documentação oficial.
- Com a chave configurada, mande a mesma pergunta com `effort` em `low` e em `high` e compare os tokens
  de saída.
- Reduza `max_tokens` para 1.024, peça um texto longo e observe o `outcome`.
