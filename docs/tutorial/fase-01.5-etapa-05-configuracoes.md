# Fase 1.5 · Etapa 05 — Configurações: as chaves de cada um

## 1. Objetivo

Criar a tela em que cada usuário cadastra, testa, troca e remove as próprias chaves de Claude, ChatGPT e
Gemini, usando o cofre da etapa anterior.

**O que você vai aprender:** conferir um dado com um serviço externo sem gastar, impedir que mensagens de
erro vazem segredos e não prender o banco enquanto se espera a rede.

---

## 2. Conceitos

### 2.1 Conferir antes de salvar

Uma chave copiada pela metade só daria erro no meio de uma conversa, longe de quem a cadastrou. Por isso, a
API pergunta ao provedor **antes** de salvar. O pedido é listar os modelos: exige uma chave válida e não gera
texto, então não custa tokens.

Se a nova chave falhar, **a anterior continua valendo**. Trocar por uma pior nunca pode quebrar o que funciona.

### 2.2 Cada provedor recusa do seu jeito

Testamos os três com uma chave inventada:

| Provedor | Resposta | Detalhe |
|---|---|---|
| Anthropic | 401 | o SDK cuida do cabeçalho e da versão da API |
| OpenAI | 401 | a mensagem **repete um pedaço da chave** |
| Google | **400** | é preciso procurar `API_KEY_INVALID` no corpo |

Quem supusesse 401 para todos diria "provedor fora do ar" a quem digitou errado a chave do Gemini.

### 2.3 "Não" e "não sei" são respostas diferentes

Se a rede cai ou o provedor está sobrecarregado, não sabemos nada sobre a chave. Dizer "chave inválida" faria
a pessoa apagar uma chave boa. Por isso há erros separados: recusada, sem permissão e não foi possível
conferir.

### 2.4 Mensagens de erro são um vazamento comum

Segredos raramente vazam pelo campo principal. Vazam pelo log, pelo endereço e pela mensagem de erro. Aqui:

- a chave vai no **cabeçalho**, nunca no endereço, que fica gravado em logs pelo caminho;
- a mensagem do provedor **não é registrada nem repassada**;
- a resposta da nossa API não tem um campo para a chave.

---

## 3. Passo a passo

### 3.1 As rotas: `app/api/provider_keys.py`

| Rota | O que faz |
|---|---|
| `GET /provider-keys` | lista provedor, 4 últimos caracteres e data |
| `PUT /provider-keys/openai` | confere e salva, ou substitui |
| `POST /provider-keys/openai/test` | confere a que está salva |
| `DELETE /provider-keys/openai` | remove |

`PUT` porque o endereço já diz qual chave é, e repetir o pedido dá no mesmo resultado. Não há id no endereço:
cada usuário só alcança as próprias.

### 3.2 A conferência: `app/llm/key_check.py`

```python
async with asyncio.timeout(TIMEOUT_SECONDS):
    response = await _ask(http, provider, key.get_secret_value())
```
São 8 segundos, menos que os 10 que a tela espera. Assim, a pessoa recebe uma explicação nossa, e não um
erro genérico de rede.

```python
raise ProviderUnavailableError from None
```
`from None` corta a ligação com o erro original, que carrega o pedido inteiro, e o pedido carrega a chave.

### 3.3 Devolver a conexão antes de esperar

```python
await session.commit()          # devolve a conexão
await check(provider, clean_key)  # pode levar segundos
```
O banco tem um número limitado de conexões. Se cada conferência segurasse uma por 8 segundos, poucas pessoas
bastariam para travar o sistema inteiro. Um teste conta as conexões ocupadas durante a conferência: zero.

### 3.4 Por que não 401

Uma chave recusada responde **422**, não 401. No nosso sistema, 401 significa "entre de novo".

### 3.5 A tela: `components/settings/key-card.tsx`

- Um cartão independente por provedor: testar um não trava os outros.
- O campo é do tipo senha, e o texto some da memória da página assim que é salvo.
- Se der erro, o que foi digitado **fica**, para corrigir sem colar de novo.
- Remover pede confirmação e lembra de revogar no site do provedor: apagar aqui não invalida a chave lá.

---

## 4. Como testar

```bash
make check
```
Esperado: **275 testes no backend** e **130 no frontend**.

Nenhum teste chama os provedores: a rede é substituída, e o SDK de verdade roda por cima.

No navegador, abra **Configurações** e digite algo inventado, com 20 letras ou mais. A tela deve dizer que o
provedor não aceitou.

---

## 5. Erros comuns / armadilhas

- **Supor o formato do erro.** Faça um pedido de verdade e olhe a resposta.
- **Registrar a resposta do provedor "para investigar".** A da OpenAI traz parte da chave.
- **Conferir gerando texto.** Custa dinheiro a cada clique em "Testar".
- **Apagar a chave antiga antes de conferir a nova.**
- **Chaves da OpenAI com permissões restritas.** Podem conversar e não listar modelos. Hoje recusamos, com
  uma mensagem que explica o motivo.

**Limite atual:** as conversas ainda usam a chave do servidor. A escolha por agente chega na Etapa 08.

---

## 6. Perguntas de entrevista

**1. Como validar uma chave de API sem gastar?**
Com uma chamada autenticada que não gera nada, como listar modelos.

**2. Por que não segurar a conexão do banco durante uma chamada externa?**
O pool é pequeno, e a chamada é lenta. Poucos pedidos simultâneos esgotariam as conexões de todos.

**3. O que responder quando o provedor está fora do ar?**
502, dizendo que não foi possível conferir. Nunca que a chave é inválida.

**4. Por onde segredos costumam vazar?**
Logs, endereços, mensagens de erro e ferramentas de monitoramento.

---

## 7. Para ir além

- Leia sobre permissões restritas de chaves e crie uma só com o necessário.
- Pense em como avisar o usuário quando uma chave salva para de funcionar.
- Compare com a Etapa 06, em que a mesma chave passa a gerar respostas.
