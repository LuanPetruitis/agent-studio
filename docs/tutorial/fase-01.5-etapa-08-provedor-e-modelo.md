# Fase 1.5 · Etapa 08 — Provedor e modelo em cada agente

## 1. Objetivo

Ligar as peças da fase: cada agente escolhe um modelo de qualquer provedor, e a conversa usa a chave que o
dono do agente cadastrou.

**O que você vai aprender:** escolher uma implementação em tempo de execução, controlar o tempo de vida de um
segredo e escrever um teste que não repete o próprio erro.

---

## 2. Conceitos

### 2.1 O caminho de uma mensagem

```
mensagem → conversa → versão do agente → modelo → provedor → chave do dono → adaptador → resposta
```
O resto do sistema não sabe qual empresa respondeu. É o ganho do padrão *adapter* das etapas 06 e 07.

### 2.2 Traga a sua própria chave (BYOK)

*Bring your own key*: cada pessoa usa e paga a própria chave. Tiramos a chave do servidor por completo. Uma
chave "de reserva" parece gentil, mas alguém pagaria sem saber. O motivo completo está na
[ADR 007](../decisoes/007-chave-de-cada-usuario.md).

### 2.3 Quanto tempo um segredo vive

| | Um cliente por mensagem | Clientes guardados na memória |
|---|---|---|
| Chave removida | para na mensagem seguinte | continua até o cliente ser descartado |
| Chaves na memória | só durante a resposta | de todos os usuários, o tempo todo |
| Velocidade | uma conexão nova por mensagem | reaproveita a conexão |

Criar o cliente leva menos de 3 ms. A conexão nova custa mais, mas é pouco perto do tempo que o modelo leva.

### 2.4 Falhar cedo

Sem chave não há resposta possível. Descobrimos isso **antes** de reservar a conversa e de abrir o streaming.
Assim, a API ainda pode responder 409, e a conversa não fica presa.

---

## 3. Passo a passo

### 3.1 O catálogo: `app/llm/catalog.py`

```python
MODEL_PROVIDERS: dict[ModelId, Provider] = {
    "claude-opus-5-6": "anthropic",
    "gpt-6.3-astra": "openai",
    ...
}
```
Por que não olhar se o nome começa com `gpt`? Porque um palpite errado enviaria a chave de uma empresa para
outra.

### 3.2 A conexão: `app/llm/connect.py`

```python
@asynccontextmanager
async def connect(provider: Provider, key: SecretStr) -> AsyncGenerator[LLMClient]:
    match provider:
        case "openai":
            openai = create_openai_client(secret)
            llm, close = OpenAILLM(openai), openai.close
    try:
        yield llm
    finally:
        with CancelScope(shield=True):
            await close()
```
- `async with connect(...)` garante o fechamento, mesmo com erro.
- `shield=True` protege o fechamento quando a pessoa sai da página no meio da resposta.

### 3.3 A ordem no serviço: `app/services/conversations.py`

```python
provider = MODEL_PROVIDERS[config.model]
try:
    key = await read_key(session, vault, workspace_id, provider)
except KeyNotFoundError:
    raise MissingProviderKeyError(provider) from None

async with connect(provider, key) as llm:
    claimed_at = await claim(session, conversation_id)
```
O `workspace_id` vem da sessão de quem está logado. Por isso a chave de outra pessoa nem chega a ser buscada.

### 3.4 O que saiu

`ANTHROPIC_API_KEY` deixou de existir no `config.py`, no `docker-compose.yml` e no `.env.example`. Se a linha
ainda estiver no seu `.env`, ela é ignorada e pode ser apagada.

### 3.5 A tela

- **Formulário:** os nove modelos aparecem agrupados por empresa.
- **Aviso de chave:** `MissingKeyNotice` aparece no formulário e no chat, com um botão para Configurações. É só
  um aviso: quem decide é a API.
- **Conversa antiga:** ela mantém a versão com que começou, talvez de outro provedor. Por isso a API passou a
  informar o `model` da conversa.
- **Gemini:** a tela avisa, antes do cadastro, que o plano gratuito usa as conversas para melhorar os produtos
  do Google.

---

## 4. Como testar

```bash
make check
```
Esperado: **380 testes no backend** e **142 no frontend**.

Para usar de verdade:

1. Rode `make up` e abra <http://localhost:3000>.
2. Em **Configurações**, cadastre uma chave com limite de gasto baixo.
3. Edite um agente, escolha um modelo desse provedor, salve e converse.
4. Remova a chave e mande outra mensagem: o chat explica o que falta.

**O que foi verificado no navegador:** o aviso sem chave, uma resposta completa vinda de um servidor local que
imita a OpenAI e a recusa da Anthropic real a uma chave inventada. **Falta** uma resposta real do ChatGPT e do
Gemini, que exige uma chave válida.

---

## 5. Erros comuns / armadilhas

- **O teste que consulta a resposta.** O primeiro teste do catálogo usava a própria tabela para saber o endereço
  esperado. Trocamos o provedor de um modelo de propósito, e nada falhou. A versão corrigida decide pelo nome do
  modelo, sem olhar a tabela.
- **Reservar a conversa antes de conferir a chave.** Ela ficaria ocupada por 15 minutos.
- **Esconder o erro atrás de uma reserva.** O sistema "funciona", e a conta chega para a pessoa errada.
- **Confiar no aviso da tela.** Ele pode estar desatualizado. A regra precisa estar na API.
- **Usar o modelo atual do agente em uma conversa antiga.** O aviso pediria a chave errada.

---

## 6. Perguntas de entrevista

**1. Como suportar vários provedores de LLM sem espalhar `if` pelo código?**
Um contrato comum, um adaptador por provedor e um único ponto que escolhe entre eles.

**2. Como você trataria chaves de API de usuários?**
Criptografadas no banco, com a chave-mestra fora dele, lidas só na hora do uso, filtradas pelo dono e nunca
devolvidas nem registradas em log.

**3. Vale guardar os clientes HTTP entre pedidos?**
Com uma chave única, sim. Com uma chave por usuário, é uma troca entre velocidade e tempo de vida do segredo. Eu
mediria antes de complicar.

**4. O que é teste de mutação?**
Colocar defeitos de propósito e ver se algum teste falha. Ele mede se os testes **percebem** erros, e não só se
passam pelo código.

---

## 7. Para ir além

- Meça o tempo até o primeiro texto na primeira e na segunda mensagem. Quanto a conexão nova pesa?
- Faça a mesma pergunta aos três provedores e anote tempo, tokens e custo: é o material do post da fase.
- Pense em como avisar o dono quando a chave dele for recusada em um agente já publicado.
