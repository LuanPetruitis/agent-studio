# Fase 1 · Etapa 07 — Playground

## 1. Objetivo

Conversar com o agente ao lado da configuração dele, vendo a resposta ser escrita e podendo pará-la.

**O que você vai aprender:** como ler streaming no navegador, manter a tela igual ao banco depois de uma
falha e mostrar o que cada resposta custou.

---

## 2. Conceitos

### 2.1 Por que um playground

Criar um agente é repetir um ciclo: **mudar, salvar, testar**. Quanto mais curto, mais ideias você
experimenta. Por isso a conversa fica ao lado do formulário, com tempo, tokens e custo de cada resposta.

### 2.2 `fetch` ou `EventSource`

O navegador tem um leitor pronto de SSE, o `EventSource`, mas ele só faz GET. Nossa mensagem vai em um
POST, então lemos o corpo da resposta com `fetch`.

| | `EventSource` | `fetch` (nosso) |
|---|---|---|
| Método | só GET | qualquer um |
| Separar os eventos | pronto | escrevemos |
| Reconectar | automático | não tem |

Reconectar sozinho seria até ruim aqui: poderia enviar e **cobrar** a pergunta de novo.

### 2.3 A rede corta em qualquer lugar

O servidor manda eventos inteiros, mas eles chegam em pedaços arbitrários:

```
pedaço 1:  event: text\ndata: {"te
pedaço 2:  xt":"ação"}\n\nevent: do
```
O corte pode cair até no meio de um "ç", que ocupa dois bytes.

### 2.4 Quem sabe a verdade é o servidor

Ao clicar em Parar, a tela tem um texto e o servidor salvou outro, talvez com algumas palavras a mais.
A tela não adivinha: pergunta ao servidor o que ficou salvo.

---

## 3. Passo a passo

### 3.1 `src/lib/chat.ts`: ler a transmissão

```ts
const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
…
const blocks = (buffer + value).split("\n\n");
buffer = blocks.pop() ?? "";
```
- `TextDecoderStream` espera os bytes que faltam de um caractere cortado.
- Cada evento termina com uma linha vazia. O último pedaço pode estar incompleto, então volta para o
  `buffer` e espera o resto.

A função termina de três formas: `done` devolve a resposta salva, `error` vira `ProviderError`, e a
conexão fechar **antes** do `done` também é uma falha. Sem essa última regra, uma queda pareceria uma
resposta curta.

O tempo limite também muda. Uma resposta longa é normal; um **silêncio** longo não. O servidor manda um
sinal de vida a cada 15 segundos, então desistimos após 45 sem receber nada.

### 3.2 Backend: um código para cada falha

O evento `error` ganhou um `code`:

```json
{"code": "unavailable", "detail": "The AI provider is busy. Try again in a moment."}
```

| Código | Significa | Quem resolve |
|---|---|---|
| `not_configured` | falta a chave | você |
| `unreachable` | a conexão falhou | a rede |
| `unavailable` | o provedor está sobrecarregado | o tempo |
| `rejected` | chave inválida, sem saldo ou pedido inválido | você |

A tela escolhe a frase em português pelo código. Comparar o texto em inglês quebraria na primeira
revisão da frase.

### 3.3 `chat.tsx`: o que acontece em cada caso

| Situação | O que a tela faz |
|---|---|
| Resposta completa | troca os pedaços pela versão salva, que vem no evento `done` |
| A pessoa parou | busca o que foi salvo e mostra "Resposta interrompida" |
| A conexão caiu | busca o que foi salvo; se nada, devolve a pergunta ao campo |
| O provedor falhou | explica e devolve a pergunta: nada foi salvo |

A busca tenta até quatro vezes, com um quarto de segundo entre elas, porque o servidor leva um instante
para perceber que saímos.

Outros detalhes:

- **A conversa só é criada na primeira mensagem.** Abrir a tela não deixa conversas vazias no banco.
- **Enter envia, Shift+Enter quebra a linha.** `isComposing` ignora o Enter que só confirma um acento.
- **A rolagem acompanha o texto**, a não ser que você suba para reler algo.
- **O leitor de tela** ouve "O agente está respondendo" e "Resposta pronta", não cada pedaço.

### 3.4 Versão nova, conversa nova

Uma conversa usa a versão com que começou (ADR 003). Depois de salvar, o chat avisa: "Você salvou a
versão 2. Abra uma nova conversa para testá-la." Sem o aviso, você testaria a configuração antiga
achando que é a nova.

### 3.5 Os números da resposta

```
Claude Haiku 5.5 · 1,2 s (primeiro texto em 0,7 s) · 173 → 134 tokens · US$ 0,0000843
```
Uma resposta interrompida mostra "custo desconhecido". Ela **foi** cobrada, mas o provedor só informa o
total no fim. Mostrar zero seria mentira.

### 3.6 Dois defeitos da Etapa 06, achados aqui

O Next.js mantém as telas anteriores **escondidas na página**. Isso causou dois problemas:

- **A tela do agente perdia tudo ao sair.** `useParams` lê o endereço atual. Na lista não há id, então
  a `key` mudava e o React recriava a tela. Agora o id vem dos `params` da página, que não mudam.
- **Ids repetidos.** Dois formulários tinham `id="name"`, e o rótulo de um podia apontar para o campo do
  outro. `useId` cria um prefixo único para cada formulário.

Os testes automáticos não pegaram nenhum dos dois, porque montam uma tela por vez.

### 3.7 Um erro real: "o provedor está sobrecarregado"

No primeiro uso, o chat mostrou essa mensagem, e ela estava **errada**. O log dizia só
`APIConnectionError`: o backend nem chegou ao provedor. A investigação:

1. Um processo novo funcionou e o servidor falhou. Parecia defeito do servidor, mas era sorte.
2. Medindo muitas conexões, o padrão apareceu: a internet perdia cerca de metade das conexões
   **IPv4**, para qualquer site. As **IPv6** funcionavam todas.
3. O Mac prefere IPv6 e não sentia nada. O Docker usa só IPv4 por padrão.

Três correções:

- **IPv6 no Docker** (`enable_ipv6: true` no `docker-compose.yml`). Com os dois caminhos, se um falha a
  conexão usa o outro.
- **Um código próprio**, `unreachable`. A mensagem errada mandava esperar o provedor, que estava bem.
- **A causa no log.** O SDK diz só "Connection error"; `describe_causes` registra o que há por baixo.

A lição: em uma falha intermitente, **um teste que passa não prova nada**. Meça várias vezes e compare
os caminhos.

---

## 4. Como testar

```bash
make check
```
Esperado: **151 testes no backend** e **55 no frontend**.

Na tela, com `make up`, abra um agente em <http://localhost:3000>:

1. Diga seu nome e depois pergunte qual é: ele lembra.
2. Peça um texto longo e clique em Parar.
3. Peça outro, vá para a lista e volte: o que foi escrito está lá.
4. Mude o tom, salve e abra uma nova conversa para comparar.

Dezesseis defeitos injetados no chat, todos pegos.

---

## 5. Erros comuns / armadilhas

- **`Name or service not known` ao subir, depois de atualizar o projeto.** A rede do Docker mudou e o
  contêiner antigo perdeu o apelido `db`. Rode `docker compose down` e `make up`. Os dados ficam.
- **Tratar cada pedaço como um evento.** Funciona na sua máquina e falha na internet.
- **Mostrar o texto do modelo como HTML.** Um texto malicioso viraria código na página. O React mostra
  como texto, e mantivemos assim.
- **Reenviar sozinho depois de uma queda.** A primeira pode ter sido salva e cobrada.
- **Apagar a pergunta quando dá erro.** A pessoa teria que escrever de novo.
- **Markdown aparece cru.** O modelo escreve `**negrito**` e a tela mostra os asteriscos. Formatar com
  segurança pede uma biblioteca; ainda não temos.
- **Recarregar a página começa outra conversa.** A antiga continua no banco, mas a tela não a lista.

---

## 6. Perguntas de entrevista

**1. Como consumir streaming de um POST no navegador?**
Com `fetch`, lendo `response.body` em pedaços, decodificando de forma incremental e guardando em um
buffer o que ainda não forma um evento completo.

**2. Como saber se a resposta terminou ou a conexão caiu?**
Com um evento explícito de fim. Se a conexão fecha sem ele, é uma falha.

**3. O usuário clicou em Parar. O que a tela mostra?**
O que o servidor salvou, que pode diferir do que chegou. O servidor é a fonte da verdade.

**4. Qual tempo limite usar em uma resposta por streaming?**
Um limite de silêncio, não de duração, combinado com sinais de vida do servidor.

**5. Por que é arriscado renderizar a resposta de um LLM como HTML?**
O texto pode ser influenciado por quem conversa ou por documentos lidos. É entrada não confiável, e
abriria espaço para XSS.

---

## 7. Para ir além

- Nas ferramentas do navegador, aba Rede, veja os eventos da requisição `messages` chegando.
- Limite a velocidade da rede na mesma aba e observe o texto chegar.
- Compare o mesmo pedido no Haiku e no Opus: tempo, custo e qualidade.
