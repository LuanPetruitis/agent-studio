# Fase 3 · Etapa 02 — Cadastro de ferramentas

## 1. Objetivo

Permitir que um agente tenha ferramentas: o que fazem, quando usar, o que preencher, para onde ir e com qual token.

**O que você vai aprender:** a descrever uma função para um modelo com JSON Schema e a guardar um token de forma que ele só
possa ir para o servidor certo.

Nada é chamado ainda. A chamada é a etapa 03, e o modelo entra na etapa 04.

---

## 2. Conceitos

### 2.1 Dois públicos, duas metades

| O modelo recebe | Fica só no backend |
|---|---|
| nome: `check_availability` | endereço: `https://api.pousada.com` |
| descrição: quando usar | caminho: `/availability` |
| parâmetros e seus tipos | token |

O modelo não precisa do endereço para escolher. E o que ele não sabe, ninguém consegue arrancar dele em uma conversa.

### 2.2 JSON Schema

É um padrão para descrever o formato de um JSON. Claude, ChatGPT e Gemini usam essa ideia:

```json
{
  "type": "object",
  "properties": {
    "check_in": {"type": "string", "format": "date", "description": "Dia da entrada"},
    "guests": {"type": "integer", "description": "Quantidade de pessoas"}
  },
  "required": ["check_in"],
  "additionalProperties": false
}
```

- **`properties`**: os campos possíveis. **`required`**: os obrigatórios.
- **`additionalProperties: false`**: não invente outros.
- Não existe tipo "data" em JSON. É um texto com `format: date`.

### 2.3 A descrição é um prompt

Segundo a documentação da Anthropic, uma descrição detalhada é de longe o que mais pesa no uso de ferramentas.

| Ruim | Boa |
|---|---|
| "Vê quartos." | "Consulta os quartos livres entre duas datas, com o preço total. Use quando a pessoa perguntar se há vaga ou quanto custa. Não faz reservas." |

A boa diz **o que faz**, **quando usar** e **o que não faz**.

### 2.4 Integração e ferramenta

Uma API tem várias operações e um token só. Por isso são duas tabelas:

```
integração "Pousada"  (endereço + token)
   ├── ferramenta list_rooms           GET /rooms
   ├── ferramenta check_availability   GET /availability
   └── ferramenta get_booking          GET /bookings/{code}
```

A comparação com outras opções está na [ADR 015](../decisoes/015-token-preso-ao-endereco.md).

---

## 3. Passo a passo

### 3.1 As tabelas (`app/models/tool.py`, migration 0018)

O próprio banco recusa o que não faz sentido, mesmo que o código tenha um defeito:

- `method = 'GET'`: por enquanto só consultas, como você aprovou.
- Sem autenticação, não pode haver token. Com autenticação, precisa haver.
- **Chave estrangeira dupla** (`integration_id` + `agent_id`): uma ferramenta nunca usa o token de outro agente.

### 3.2 As regras do cadastro (`app/schemas/tool.py`)

- **Nome:** letras minúsculas, números e `_`, até 64. É o que os três provedores aceitam.
- **Caminho:** começa com `/`, sem `?` e sem `..`. Os espaços como `{code}` precisam combinar com os parâmetros.
- **Parâmetros:** a pessoa preenche uma lista simples, e nós geramos o JSON Schema. Ninguém precisa escrever JSON.
- **Cabeçalhos proibidos:** o token não pode ir em `Host` ou `Content-Length`, que mudam o próprio pedido.

### 3.3 O endereço (`app/services/addresses.py`)

```python
clean_address("https://evil.com\\@example.com")   # -> "https://evil.com/@example.com"
```

Esse endereço é uma armadilha: alguns programas entendem `example.com`, outros `evil.com`. Guardamos **o que foi entendido**, não o
que foi digitado. Assim, quem confere e quem chama leem a mesma coisa.

Só vale `https://`. Sem ele, qualquer rede no caminho leria o token. A exceção é a pousada, e só em desenvolvimento.

### 3.4 O token preso ao endereço (`app/services/integrations.py`)

```python
return f"integration_token:{integration_id}:{origin_of(base_url)}"
```

O cofre da Fase 1.5 exige dizer **o lugar** de cada segredo, na hora de guardar e de ler. Aqui o lugar inclui o servidor. Imagine
que alguém troque o endereço para `evil.com`:

1. **Pela tela:** a API responde `token_required`. É preciso digitar o token de novo.
2. **Direto no banco:** o lugar deixa de combinar, e o token não abre.

### 3.5 O que o modelo vai ver (`app/services/tools.py`)

`define` transforma o cadastro na definição para o modelo. A API devolve essa parte no campo `definition`, para você conferir.

Há um limite de 30 ferramentas por agente. Cada uma ligada vai em **toda** mensagem, e esses tokens são pagos.

---

## 4. Como testar

```bash
make check
```

Pela API, em <http://localhost:8000/docs> (entre antes na sua conta, na página):

1. Em `POST /agents/{agent_id}/integrations`, cadastre a pousada:

```json
{
  "name": "Pousada Maré Mansa",
  "base_url": "http://demo-apis:8000",
  "auth_kind": "bearer",
  "token": "demo-token"
}
```

2. Em `POST /agents/{agent_id}/tools`, cadastre uma ferramenta com o `id` recebido:

```json
{
  "integration_id": "COLE_O_ID_AQUI",
  "name": "get_booking",
  "description": "Consulta uma reserva pelo código. Use quando a pessoa informar um código como MM-1A2B3C4D.",
  "path": "/bookings/{code}",
  "parameters": [
    {"name": "code", "description": "O código da reserva", "type": "string", "location": "path", "required": true}
  ]
}
```

Olhe o campo `definition` da resposta. O endereço aparece ali? O token aparece em algum lugar?

O endereço é `demo-apis:8000`, e não `localhost:8200`, porque quem chama é o contêiner do backend.

---

## 5. Erros comuns / armadilhas

- **Mostrar o token para "conferir".** Uma vez salvo, ele não volta. Só os quatro últimos caracteres, e só se for longo.
- **Manter o token ao trocar o endereço.** Bastaria editar o cadastro para receber o token em outro servidor.
- **Aceitar quebra de linha no token.** Ela permitiria criar outros cabeçalhos no pedido.
- **Nomes genéricos.** Entre `get_data` e `get_info`, o modelo escolhe no escuro.
- **Conferir o limite sem esperar a vez.** Dez pedidos simultâneos veem "há lugar" ao mesmo tempo. Por isso travamos o agente antes.

**O que os defeitos de propósito ensinaram:** de 36, quatro escaparam na primeira vez. Dois porque os testes usavam **outro usuário**,
mas não **outro agente do mesmo usuário**. Isolamento tem mais de um nível.

**Limites conhecidos:**

- `https://10.0.0.1` ainda é aceito no cadastro. Bloquear endereços internos é o assunto da próxima etapa, porque um nome pode mudar
  de destino depois de cadastrado.
- Só parâmetros simples: texto, número, sim/não e data. Listas e objetos ficam de fora.

---

## 6. Perguntas de entrevista

1. **O que você envia ao modelo para ele usar uma ferramenta?**
   Nome, descrição e um JSON Schema dos parâmetros. Endereço e credenciais ficam no servidor.
2. **O agente chama a ferramenta errada. Por onde começar?**
   Pela descrição: o que faz, quando usar, o que não faz. Depois, reduzir ferramentas parecidas.
3. **Como guardar o token de uma API de terceiros?**
   Criptografado, com a chave mestra fora do banco, e ligado ao servidor a que pertence. Hash não serve, porque preciso do valor
   original para chamar.
4. **Por que não aceitar qualquer endereço?**
   Porque o servidor faz a chamada. Um endereço interno daria acesso a sistemas que a pessoa não alcança. É o SSRF.
5. **Por que limitar o número de ferramentas?**
   Todas vão em cada mensagem: custam tokens e tornam a escolha mais difícil.

---

## 7. Para ir além

- Leia [Define tools](https://platform.claude.com/docs/en/agents-and-tools/tool-use/define-tools), da Anthropic.
- **Desafio:** escreva a descrição de `list_rooms` de modo que o modelo não a confunda com `check_availability`.
- **Próxima etapa:** fazer a chamada de verdade, sem deixar ninguém usar o nosso servidor para alcançar a rede interna.
