# Fase 3 · Etapa 06 — Telas para cadastrar e testar ferramentas

## 1. Objetivo

Criar a aba **Ferramentas** do agente: cadastrar uma API, descrever cada consulta e fazer a chamada na hora.

**O que você vai aprender:** como traduzir um conceito técnico para um formulário, como tratar um segredo na tela e por que testar a
ferramenta sem o modelo economiza tempo e dinheiro.

---

## 2. Conceitos

### 2.1 API e ferramenta são coisas diferentes

- **API** (no código, *integration*): endereço base, forma de autenticação e token. Você cadastra uma vez.
- **Ferramenta**: uma consulta dessa API, com nome, descrição, caminho e parâmetros. Uma API pode ter várias.

Assim o token fica em um lugar só. Trocar o token não obriga a mexer em cada ferramenta.

### 2.2 A descrição é parte do prompt

O modelo decide se usa a ferramenta lendo o nome e a descrição. "Consulta quartos" é fraco. "Mostra os quartos livres e o preço em um
período. Use quando a pessoa perguntar por vagas ou valores" diz **o que devolve** e **quando usar**. Por isso o campo se chama
"Quando usar" na tela.

### 2.3 Testar sem o modelo

Quando um agente erra, há dois suspeitos: a chamada ou o modelo. O botão **Testar** separa os dois. Você preenche os valores no lugar
do modelo, e a tela mostra exatamente o texto que ele receberia. Se o teste funciona e o chat não, o problema está na descrição.

### 2.4 Segredo só de ida

O token vai da tela para o servidor e nunca volta. Ao editar, o campo aparece vazio, e vazio significa "manter o atual".

---

## 3. Passo a passo

### 3.1 Falar com o backend (`src/lib/tools.ts`)

Aqui ficam os tipos, os pedidos e a tradução dos erros. Três decisões:

**A tela deduz onde vai o parâmetro.** O backend separa `path` de `query`. A pessoa não precisa saber disso: se o caminho tem
`{codigo}`, o parâmetro `codigo` vai no caminho e é obrigatório. Os outros vão na consulta.

**"Lista de opções" é um tipo na tela.** No backend é um texto com `choices`. Para a pessoa, é mais claro escolher um tipo.

**O teste espera mais.** Nossos pedidos desistem em 10 segundos, e uma ferramenta pode levar 15. Sem um prazo próprio, a tela diria
"sem conexão" justamente ao testar uma API lenta.

### 3.2 Erros ao lado do campo

O backend continua dono das regras. Ele responde com o lugar do erro:

```json
{ "type": "string_pattern_mismatch", "loc": ["body", "parameters", 0, "name"] }
```

`describeSaveToolError` transforma o lugar em `parameters.0.name`, e o formulário mostra a frase naquele campo. Só conferimos na tela o que
depende de **dois campos**, como um `{codigo}` sem explicação. Nesse caso o backend recusa sem dizer onde.

### 3.3 Os componentes (`src/components/agents/`)

| Arquivo | Papel |
|---|---|
| `agent-tools.tsx` | A aba, com a lista de APIs |
| `use-tools.ts` | Carrega APIs e ferramentas, e recarrega depois de uma mudança |
| `integration-card.tsx`, `integration-form.tsx` | Uma API e o formulário dela |
| `tool-item.tsx`, `tool-form.tsx`, `parameter-fields.tsx` | Uma ferramenta, o formulário e cada parâmetro |
| `tool-tester.tsx` | O teste da chamada |
| `confirm-delete.tsx` | A confirmação antes de apagar |

### 3.4 O teste (`tool-tester.tsx`)

O formulário nasce dos parâmetros: data vira calendário, lista vira seleção. Cada valor vai com o tipo certo, porque `"2"` e `2` são
diferentes em JSON. Campo vazio **não é enviado**: não preencher é diferente de responder "não".

A resposta aparece como texto puro. Ela vem de fora e não é confiável: um `<script>` ali seria só texto.

O item "Ver o que o modelo sabe" mostra a definição enviada ao modelo. Procure o endereço e o token: eles não estão lá.

---

## 4. Como testar

```bash
make up
```

1. Abra um agente em `http://localhost:3000` e clique em **Ferramentas** → **Cadastrar API**.
2. Nome `Pousada`, endereço `http://demo-apis:8000`, token `demo-token`.
3. **Adicionar ferramenta**: nome `consultar_disponibilidade`, caminho `/availability`.
4. Três parâmetros: `check_in` e `check_out` (Data) e `guests` (Número inteiro).
5. **Salvar** → **Testar** → **Chamar agora**. Teste vazio, depois com datas futuras.

Com uma chave em **Configurações**, pergunte no chat ao lado: *"Tem quarto livre de 15 a 17 de janeiro para duas pessoas?"*

```bash
cd frontend && npx vitest run src/components/agents/agent-tools.test.tsx
```

---

## 5. Erros comuns / armadilhas

- **Usar `localhost` no endereço da API de demonstração.** O backend roda em um contêiner, e lá `localhost` é o próprio contêiner. Use
  `http://demo-apis:8000`.
- **Preencher o campo do token com asteriscos.** Alguém salva sem querer, e os asteriscos viram o token.
- **Tratar vazio como `false` ou zero.** `Number("")` é `0` em JavaScript. O teste mandaria um valor que ninguém digitou.
- **Repetir todas as regras na tela.** Quando uma mudar no backend, as duas discordam.
- **Editar em duas abas.** A última que salvar vence. As ferramentas ainda não têm versões, ao contrário da configuração.

---

## 6. Perguntas de entrevista

**Como descrever bem uma ferramenta para um modelo?**
Dizer o que ela devolve e quando usar, e explicar cada parâmetro. Nomes claros ajudam mais que textos longos.

**Como editar um registro que tem um segredo, sem mostrar o segredo?**
O servidor devolve só os últimos caracteres. O campo vem vazio, e vazio mantém o valor salvo.

**Onde validar: na tela ou no servidor?**
No servidor, sempre. Na tela, só para ajudar a pessoa mais cedo.

**Por que mostrar a resposta bruta no teste?**
Porque é o que o modelo lê. Uma versão formatada esconderia problemas, como uma resposta enorme ou cortada.

---

## 7. Para ir além

- Piore a descrição de uma ferramenta de propósito e veja se o modelo ainda a escolhe.
- Cadastre `GET /bookings/{code}` e teste com um código que não existe. O que o modelo leria?
- Leia [Writing tools for agents](https://www.anthropic.com/research/writing-tools-for-agents), da Anthropic.
