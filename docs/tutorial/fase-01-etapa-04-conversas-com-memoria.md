# Fase 1 · Etapa 04 — Conversas com memória

> Na Etapa 05, `POST /conversations/{id}/messages` passou a transmitir a resposta aos poucos. Para rodar
> o código como descrito aqui, use o commit `3451f32`.

## 1. Objetivo

Fazer o agente lembrar do que foi dito e registrar quanto cada resposta custou e demorou.

**O que você vai aprender:** como se dá memória a um LLM, por que conversas longas custam mais, como
calcular custo de verdade e como evitar duas respostas ao mesmo tempo na mesma conversa.

---

## 2. Conceitos

### 2.1 A memória é nossa, não do modelo

O modelo só sabe o que vai na requisição. Para ele "lembrar", salvamos as mensagens e reenviamos
tudo a cada vez:

```
1ª chamada: [Luan]
2ª chamada: [Luan] [Olá, Luan!] [Quero trocar uma camiseta]
3ª chamada: [Luan] [Olá, Luan!] [Quero trocar…] [Recomendo…] [Qual é o meu nome?]
```

### 2.2 O custo cresce com a conversa

Tokens medidos na nossa conversa de teste, com o Haiku 5.5:

| Mensagem | Entrada | Saída | Custo (US$) | Tempo |
|---|---|---|---|---|
| "Luan" | 142 | 36 | 0,0000322 | 0,8 s |
| "Quero trocar uma camiseta. Qual é o prazo?" | 202 | 133 | 0,0000867 | 1,2 s |
| "Qual é o meu nome e o que eu quero trocar?" | 357 | 23 | 0,0000472 | 0,5 s |

A terceira pergunta é curta, mas a entrada foi 2,5 vezes a da primeira, porque leva o histórico
junto. Sem limite, o total gasto cresce com o **quadrado** do número de mensagens.

Há três saídas comuns:

| Estratégia | Vantagem | Custo |
|---|---|---|
| **Janela**: enviar só as últimas N (a nossa) | simples e previsível | esquece o começo |
| Resumir as antigas | guarda o essencial | mais uma chamada, e o resumo perde detalhes |
| Cache de prompt | a parte repetida fica bem mais barata | o começo precisa ser idêntico (Fase 6) |

### 2.3 A conversa fixa a versão do agente

Se alguém editar o agente no meio de um atendimento, a conversa aberta continua com a versão em que
começou. Assim o agente não muda de comportamento de repente, e sabemos qual configuração gerou cada
resposta. Para testar uma mudança, abra uma conversa nova.

A decisão está na [ADR 003](../decisoes/003-conversa-fixa-versao-e-uma-resposta-por-vez.md).

---

## 3. Passo a passo

### 3.1 `app/models/conversation.py`: as tabelas

- `conversations`: agente, versão e `answering_since` (explicada em 3.4).
- `messages`: posição, papel, texto e, só nas respostas do agente, resultado, modelo, tokens, custo e
  latência.

**`position` em vez de ordenar por data:** duas mensagens podem ter a mesma data. A posição é única
por conversa.

```python
"num_nulls(outcome, model, input_tokens, output_tokens, latency_ms) = "
"CASE role WHEN 'assistant' THEN 0 ELSE 5 END"
```
O banco conta as colunas vazias: nenhuma na mensagem do agente, todas na do usuário.

A chave estrangeira não tem `CASCADE`, de propósito: um agente com conversas não pode ser apagado, só
arquivado.

### 3.2 `app/llm/pricing.py`: quanto custou

```python
return (input_tokens * input_price + output_tokens * output_price) / MILLION
```
- **`Decimal`, não `float`.** Em `float`, `0.1 + 0.2` não dá `0.3`. Somando milhares de custos, o erro
  aparece.
- **Preço desconhecido é `None`, não zero.** Zero diria que a resposta foi grátis.
- O Haiku cobra cinco vezes mais quando a entrada passa de 100 mil tokens, e sobre o pedido inteiro.

**A armadilha do fallback:** quando o Opus recusa e outro modelo responde, o `usage` principal mostra
só a última tentativa. As demais ficam em `usage.iterations`, cada uma com o preço do seu modelo. A
função `total_cost` soma todas. Algumas recusas não são cobradas, então nosso valor pode ficar um
pouco acima da fatura.

### 3.3 `build_history`: o que volta para o modelo

```python
for question, answer in zip(messages[::2], messages[1::2], strict=True):
    if answer.text.strip():
```
Percorremos os pares pergunta e resposta. Uma recusa tem texto vazio, e a API rejeita mensagem vazia:
sem esse `if`, **uma única recusa quebraria a conversa para sempre**. O par continua no banco, só não
é reenviado.

`HISTORY_LIMIT = 40` são 20 perguntas com suas respostas. O número é par para o envio sempre começar
por uma mensagem do usuário.

### 3.4 `claim`: uma resposta por vez

Dois cliques em "enviar" gerariam duas respostas, pagas, com históricos incompletos. Antes de chamar o
modelo, a requisição reserva a conversa:

```python
update(Conversation)
.where(Conversation.id == conversation_id, or_(answering_since.is_(None), <reserva vencida>))
.values(answering_since=func.now())
```
Verificar e gravar no **mesmo comando** garante um só vencedor. Os outros recebem 409.

Por que não um `SELECT … FOR UPDATE`, como na edição do agente? Porque ele seguraria uma conexão
durante toda a resposta, o problema da etapa anterior. A reserva fica gravada, e a conexão volta ao
pool.

| Situação | O que acontece |
|---|---|
| Resposta normal | salva o par e libera |
| Erro do provedor ou cancelamento | não salva nada e libera: basta reenviar |
| O servidor cai no meio | a reserva vence em 15 minutos |

### 3.5 `save_turn`: pergunta e resposta juntas

As duas mensagens entram na mesma transação. O histórico nunca fica com uma pergunta sem resposta, e é
por isso que `build_history` pode confiar nos pares.

### 3.6 A mensagem de boas-vindas

A tela mostra "Olá! Qual é o seu nome?", e o usuário responde só "Luan". Sem saber da pergunta, o
modelo não entenderia. Como a conversa enviada precisa começar pelo usuário, a mensagem vai no system
prompt, na seção `<welcome_message>`.

### 3.7 As rotas

| Rota | O que faz |
|---|---|
| `POST /agents/{id}/conversations` | abre uma conversa |
| `POST /conversations/{id}/messages` | envia a mensagem e devolve a resposta |
| `GET /conversations/{id}` | conversa com todas as mensagens |

A rota `/reply`, sem memória, foi removida.

O custo vai no JSON como texto (`"0.00003220"`), sempre com oito casas. Os testes mostraram que, sem
isso, o mesmo valor saía `0.0008` ao enviar e `0.00080000` ao ler.

---

## 4. Como testar

```bash
make check-backend
```
Esperado: **138 testes passando**.

> Desde a Etapa 08 da Fase 1.5, a chave é cadastrada na tela **Configurações**, e não mais no `.env`.

Para conversar de verdade, com a chave no `.env`, rode `make up` e abra <http://localhost:8000/docs>:

1. Crie um agente com o modelo `claude-haiku-5-5`.
2. Abra uma conversa em `POST /agents/{id}/conversations`.
3. Diga seu nome em `POST /conversations/{id}/messages` e, na mensagem seguinte, pergunte qual é.
4. Veja os `input_tokens` subirem a cada mensagem.

Treze defeitos injetados, todos pegos. Dois deles, porém, **travavam** os testes em vez de reprová-los.
O LLM lento usado nos testes ganhou um limite de 3 segundos.

---

## 5. Erros comuns / armadilhas

- **Reenviar mensagem vazia.** A API responde 400, e a conversa não anda mais.
- **Histórico sem limite.** O custo cresce até estourar a janela de contexto.
- **Salvar a pergunta antes de ter a resposta.** Uma falha deixa a pergunta solta, e o reenvio a
  duplica.
- **Reserva sem prazo.** Se o servidor cair, a conversa trava para sempre.
- **Confiar só em `usage.input_tokens` com fallback.** Parte do gasto some do relatório.
- **Buscar conversa só pelo id.** Sem o filtro de workspace, quem souber o id lê a conversa alheia.

---

## 6. Perguntas de entrevista

**1. Como você implementa memória em um chat com LLM?**
Salvo as mensagens e reenvio as recentes a cada chamada. Quando a janela não basta, resumo as antigas
ou busco as relevantes.

**2. Por que uma conversa longa fica cara, e o que fazer?**
Cada mensagem paga de novo todo o histórico. Limito a janela, resumo o que é antigo e uso cache de
prompt na parte que se repete.

**3. Como impedir duas respostas simultâneas na mesma conversa?**
Com uma reserva gravada por um `UPDATE` condicional, com prazo de validade. Uma trava de linha
funcionaria, mas prenderia uma conexão durante toda a chamada.

**4. Como você calcula o custo por mensagem?**
Tokens de cada tentativa vezes o preço do modelo que a executou, em `Decimal`, gravado na hora. Se o
preço mudar depois, o histórico continua certo.

**5. O que acontece com uma conversa aberta quando o prompt do agente muda?**
Ela continua na versão em que começou. As novas usam a versão atual.

---

## 7. Para ir além

- Leia [Context windows](https://platform.claude.com/docs/en/build-with-claude/context-windows) e
  [Prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching).
- Mude `HISTORY_LIMIT` para 2, converse e descubra em que mensagem o agente esquece seu nome.
- Calcule o custo de uma conversa de 20 mensagens no Opus 5.6 e no Haiku 5.5.
- Pesquise os blocos de raciocínio (*thinking*). Hoje reenviamos só o texto, o que é permitido, mas o
  modelo perde o raciocínio anterior. Com ferramentas, na Fase 3, devolvê-los será obrigatório.
