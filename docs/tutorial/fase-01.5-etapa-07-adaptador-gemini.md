# Fase 1.5 · Etapa 07 — O adaptador do Gemini

## 1. Objetivo

Ensinar o backend a conversar com os modelos do Google e, com três provedores lado a lado, ver o que é comum a
todos e o que é particular de cada um.

**O que você vai aprender:** traduzir uma escala que não encaixa, distinguir recusa de falha, somar tokens de
raciocínio e desconfiar da documentação testando com um pedido real.

---

## 2. Conceitos

### 2.1 Qual API usar

A maioria dos tutoriais do Gemini usa `generateContent`. Desde junho de 2026, o Google a chama de legada e
recomenda a **Interactions API**. As duas funcionam, mas os recursos novos chegam só na segunda.

### 2.2 Os três lado a lado

| | Claude | ChatGPT | Gemini |
|---|---|---|---|
| System prompt | `system` | mensagem `developer` | `system_instruction` |
| Papel do agente | `assistant` | `assistant` | passo `model_output` |
| Níveis de esforço | 5 | 5 | 3 ou 4, conforme o modelo |
| Tokens de entrada | no começo | no fim | no fim |
| Raciocínio na contagem | dentro da saída | dentro da saída | **separado** |
| Texto completo no fim | sim | sim | **não** |
| Bloqueio de segurança | resposta | resposta | **erro 400** |
| Tentativas do SDK | 3 | 3 | 5 (mudamos para 3) |

### 2.3 Recusa não é falha

Quando o filtro do Google bloqueia uma mensagem, a API devolve um **erro**, sem contar tokens. Tratar como
falha diria "o provedor rejeitou o pedido", como se o sistema estivesse mal configurado. Para quem conversa, é
a mesma coisa que uma recusa do Claude, então vira `refused`.

O adaptador traduz o **significado**, não só o formato.

### 2.4 O plano gratuito tem um preço

Segundo a página de preços, no plano gratuito o Google **usa o conteúdo para melhorar os produtos dele**. No
pago, não. Para um agente que conversa com clientes, isso decide qual plano usar.

---

## 3. Passo a passo

### 3.1 O pedido: `app/llm/gemini_client.py`

```python
stream = await self._client.aio.interactions.create(
    model=request.model,
    system_instruction=request.system,
    input=[to_param(message) for message in request.messages],
    generation_config={"thinking_level": ..., "max_output_tokens": ...},
    store=False,
    stream=True,
)
```
`store=False` porque, como a OpenAI, o Google guarda a conversa por padrão.

### 3.2 Uma escala que não encaixa

```python
if request.effort in ("xhigh", "max"):
    return "high" if request.model == "gemini-4-carbon" else "xhigh"
return request.effort
```
Nossa escala vai até `max`. O Gemini para em `xhigh`, e o Carbon em `high`. Usamos o nível mais próximo em vez
de devolver erro: quem pede "o máximo" quer o máximo que existe.

### 3.3 Somar o raciocínio

```python
output_tokens = (usage.total_output_tokens or 0) + (usage.total_thought_tokens or 0)
```
No exemplo da documentação são 90 tokens de texto e 245 de raciocínio, todos cobrados como saída. Ignorar o
segundo número mostraria **um quarto** do custo real da saída.

### 3.4 Montar o texto

O evento final traz os números, mas não o texto. Por isso o adaptador junta os pedaços enquanto os repassa.

### 3.5 O erro que a documentação não mostra

A documentação diz que uma chave inválida responde 401 com `{"error": {"code": "authentication"}}`. Com uma
chave inventada, veio isto:

```json
[{"error": {"code": 400, "status": "INVALID_ARGUMENT", "details": [{"reason": "API_KEY_INVALID"}]}}]
```
Outro status, outro formato e **dentro de uma lista**. A função `error_code` entende os dois, e a resposta real
virou caso de teste.

### 3.6 O banco aceita recusa sem contagem: migration `0009`

Na etapa anterior, só uma resposta interrompida podia ter tokens desconhecidos. Agora, a recusa também pode.
Respostas completas continuam obrigadas a ter os dois números.

### 3.7 Preços: `app/llm/pricing.py`

Entraram `gemini-4-carbon`, `gemini-4-neon` e `gemini-helium`, com 95% de desconto no que vem do cache.

O valor é o do plano **pago**. No gratuito o custo é zero, mas a resposta não diz qual plano foi usado.

---

## 4. Como testar

```bash
make check
```
Esperado: **361 testes no backend** e **130 no frontend**.

**Limites atuais:**

- uma resposta real do Gemini ainda não foi testada, porque exige uma chave;
- a tela ainda não oferece esses modelos: a escolha chega na Etapa 08;
- a documentação pede para reenviar os blocos de raciocínio nas conversas sem armazenamento. Guardamos só o
  texto, como nos outros provedores. É um ponto a conferir na primeira conversa real e na Fase 3, com
  ferramentas;
- a partir de **12/01/2027**, o Google passa a cobrar a gravação no cache. Até o cálculo ser atualizado, o custo
  mostrado em conversas longas ficará um pouco abaixo do real.

---

## 5. Erros comuns / armadilhas

- **Seguir um tutorial antigo.** Veja a data e procure a palavra *legacy*.
- **Confiar só na documentação de erros.** Provoque um erro de verdade e guarde a resposta como teste.
- **Tratar bloqueio de segurança como falha.** A pessoa tentaria de novo para sempre.
- **Esquecer os tokens de raciocínio.** O custo parece ótimo, até a fatura chegar.
- **Repetir pedido com a cota diária esgotada.** O status é 429, mas só volta no dia seguinte.
- **Entregar um cliente HTTP pronto ao SDK do Google.** Ele não o fecha por você.

---

## 6. Perguntas de entrevista

**1. O que você aprendeu integrando três provedores de LLM?**
Os campos parecidos são a parte fácil. O difícil é o comportamento: quando os tokens são contados, como uma
recusa chega e o que é guardado por padrão.

**2. Como tratar parâmetros que um provedor não suporta?**
Traduzir para o mais próximo quando a intenção se mantém, e deixar isso documentado. Se a intenção se perde,
recusar com uma mensagem clara.

**3. Por que o custo por token não basta para comparar modelos?**
Cada modelo usa uma quantidade diferente de tokens para a mesma tarefa, incluindo o raciocínio. Compara-se o
custo por tarefa resolvida.

**4. Como testar uma integração sem gastar?**
SDK real com rede simulada, casos copiados de respostas reais e um pedido com chave inválida para conferir
endereço, cabeçalhos e formato de erro.

---

## 7. Para ir além

- Leia o [guia de migração para a Interactions API](https://ai.google.dev/gemini-api/docs/migrate-to-interactions).
- Compare os [níveis de raciocínio](https://ai.google.dev/gemini-api/docs/thinking) dos modelos do Gemini.
- Faça a mesma pergunta aos três provedores depois da Etapa 08 e compare tempo, tokens e custo. É o material do
  post desta fase.
