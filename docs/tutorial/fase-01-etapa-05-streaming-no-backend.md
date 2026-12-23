# Fase 1 · Etapa 05 — Streaming no backend

## 1. Objetivo

Enviar a resposta enquanto o modelo escreve e deixar o usuário interrompê-la.

**O que você vai aprender:** o que é SSE, como medir a espera pela primeira palavra, como tratar erros
depois que a resposta começou e como cancelar sem deixar nada pela metade.

---

## 2. Conceitos

### 2.1 O tempo total não muda, a espera muda

Medido com o Haiku 5.5, pedindo uma história de uns seis parágrafos:

| | Sem streaming | Com streaming |
|---|---|---|
| Primeira palavra na tela | 7,4 s | **0,9 s** |
| Resposta completa | 7,4 s | 7,4 s |

O modelo gera um pedaço de cada vez, de qualquer forma. O streaming só para de esconder isso. A métrica
se chama *time to first token*; a nossa, `first_text_ms`, conta até o primeiro **texto visível**,
porque o raciocínio vem antes e não aparece.

### 2.2 SSE (Server-Sent Events)

É uma resposta HTTP comum que não termina de uma vez. O servidor escreve blocos de texto separados por
uma linha em branco:

```
event: text
data: {"text":"Ao amanhecer"}

event: text
data: {"text":", o navio"}

event: done
data: {"role":"assistant","text":"Ao amanhecer, o navio…","outcome":"complete", …}
```

| Evento | Quando | O que a tela faz |
|---|---|---|
| `text` | cada pedaço | acrescenta ao texto |
| `done` | terminou e está salvo | **troca** o texto pelo definitivo |
| `error` | o provedor falhou | mostra o aviso e oferece reenviar |

**Por que trocar no `done`?** O modelo pode recusar depois de ter escrito algo. Nesse caso o texto
definitivo é vazio, e os pedaços precisam sumir da tela.

A comparação com WebSocket está na [ADR 004](../decisoes/004-streaming-com-sse.md).

### 2.3 Depois do primeiro byte, não há mais 404

O código de status vai no começo da resposta. Se o provedor falhar no meio, o `200` já foi. Por isso:

- o que dá para verificar **antes** (conversa existe, agente ativo, conversa livre) vira 404 ou 409;
- o que falha **depois** vira um evento `error`.

---

## 3. Passo a passo

### 3.1 `app/llm/base.py`: de uma resposta para vários eventos

```python
LLMEvent = LLMStarted | TextDelta | LLMResponse
```
`stream` substituiu `complete`. É um **gerador assíncrono**: uma função que entrega valores com
`yield` e pausa entre um e outro. O último valor é sempre a resposta completa, com tokens e custo.

### 3.2 `app/llm/anthropic_client.py`

```python
async for event in stream:
    if event.type == "message_start":
        yield LLMStarted(...)
    elif event.type == "text":
        yield TextDelta(event.text)
```
O raciocínio chega em outros tipos de evento, que ignoramos.

Se a transmissão acabar sem `stop_reason`, a resposta foi cortada na rede. Tratamos como falha, para
não salvar meia resposta como completa.

### 3.3 `Answer`: uma resposta sendo escrita

A classe, em `app/services/conversations.py`, tem dois métodos principais:

- `events()` repassa os pedaços, acumula o texto e salva no fim;
- `finish()` sempre roda e resolve o que sobrou.

| Como terminou | O que `finish` faz |
|---|---|
| Completa | nada: já está salva |
| Falha do provedor | libera a conversa, sem salvar |
| Usuário saiu antes de o modelo começar | libera a conversa, sem salvar |
| Usuário saiu no meio | salva o que foi escrito, com `outcome = "stopped"` |

Numa resposta interrompida, `output_tokens` e `cost_usd` ficam `NULL`, pois o provedor só informa o
total no final. É **desconhecido**, não zero.

### 3.4 Cancelar sem quebrar

Quando a pessoa fecha a página, o servidor cancela a tarefa: o próximo `await` levanta
`CancelledError`. O problema é que a limpeza **também usa `await`**, e seria cancelada junto.

```python
finally:
    with CancelScope(shield=True):
        await answer.finish()
```
O `shield` protege o bloco: o cancelamento espera ele terminar. Sem isso, a conversa ficaria reservada
por 15 minutos.

### 3.5 A rota

```python
async def send_message(answer: Annotated[Answer, Depends(open_answer)]) -> AsyncIterator[ServerSentEvent]:
```
**Por que abrir a resposta numa dependência?** Por dois motivos:

1. Ela roda antes do primeiro byte, quando 404 e 409 ainda são possíveis.
2. O FastAPI sempre executa o final dela. Já um gerador abandonado no meio só seria limpo quando o
   Python resolvesse descartá-lo.

O FastAPI também envia `: ping` a cada 15 segundos de silêncio. Sem isso, um proxy poderia derrubar a
conexão enquanto o modelo raciocina.

### 3.6 A migration, escrita à mão

O Alembic não percebe mudança em regras `CHECK`. E a primeira versão do `downgrade` falhava se houvesse
uma resposta interrompida, porque as regras antigas não a aceitam. Agora ele a converte em cortada
(`truncated`), com zero tokens de saída. Teste sempre a volta **com dados**, não só com tabelas vazias.

---

## 4. Como testar

```bash
make check-backend
```
Esperado: **150 testes passando**.

Alguns usam um servidor HTTP de verdade. O cliente em memória só entrega a resposta pronta, então
passaria mesmo que nada fosse transmitido aos poucos.

Para ver o texto chegando, crie um agente e uma conversa em <http://localhost:8000/docs> e rode, com o
id da conversa:

```bash
curl -N -H "Content-Type: application/json" -d '{"text":"Conte uma história curta"}' http://localhost:8000/conversations/ID_DA_CONVERSA/messages
```
Repita com uma história longa e aperte `Ctrl+C` no meio. Depois abra `GET /conversations/{id}`: a
resposta estará lá, com `"outcome": "stopped"`.

Doze defeitos injetados: nove pegos de primeira. Os três que escaparam estavam na limpeza e ganharam
testes próprios.

---

## 5. Erros comuns / armadilhas

- **Fechar só o lado do usuário.** Se a conexão com o provedor continuar aberta, o modelo segue
  escrevendo para ninguém.
- **Limpeza com `await` sem proteção.** O cancelamento a interrompe também.
- **`except Exception` para cancelamento.** `CancelledError` não é uma `Exception`.
- **Achar que `200` é sucesso.** A tela precisa tratar `error` e também a conexão que cai sem `done`.
- **Proxy que acumula a resposta.** O Nginx faz isso por padrão. O cabeçalho `X-Accel-Buffering: no`
  desliga, e o FastAPI já o envia.
- **`EventSource` do navegador.** Só faz `GET`. Na Etapa 07 usaremos `fetch`.

---

## 6. Perguntas de entrevista

**1. Por que usar streaming em um chat com LLM?**
Porque reduz a espera percebida. O tempo total é o mesmo, mas a pessoa começa a ler em menos de um
segundo e pode parar uma resposta ruim.

**2. SSE ou WebSocket?**
SSE quando só o servidor envia aos poucos: é HTTP comum e mais simples. WebSocket quando os dois lados
falam a qualquer momento, como em voz.

**3. Como tratar um erro no meio da transmissão?**
O status já foi enviado, então o erro vira um evento. O cliente também trata o fim sem evento final
como falha.

**4. O que precisa acontecer quando o usuário cancela?**
Fechar a conexão com o provedor, salvar ou descartar o parcial e liberar os recursos, tudo protegido do
próprio cancelamento.

**5. Quais métricas de latência você acompanha?**
Tempo até o primeiro texto, que define a sensação de velocidade, e tempo total.

---

## 7. Para ir além

- Leia [Streaming messages](https://platform.claude.com/docs/en/build-with-claude/streaming).
- Compare `first_text_ms` com `effort` em `low` e em `high`. O raciocínio acontece antes do texto.
- Remova o `shield` de `open_answer`, rode os testes e leia a falha.
- Pense em como continuar uma resposta depois que a internet do celular cai.
