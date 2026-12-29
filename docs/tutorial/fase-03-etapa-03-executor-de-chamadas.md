# Fase 3 · Etapa 03 — O executor de chamadas

## 1. Objetivo

Fazer a chamada de verdade: receber os valores que o modelo preencheu, montar o pedido, chamar a API e devolver um resultado que o
modelo entenda.

**O que você vai aprender:** o que é SSRF e por que a defesa óbvia não basta, como tratar o que um modelo escreve e por que uma
falha também é uma resposta.

O modelo ainda não participa. Ele entra na etapa 04. Aqui você faz o papel dele.

---

## 2. Conceitos

### 2.1 SSRF: usar o servidor dos outros

SSRF (*Server-Side Request Forgery*) é fazer um servidor chamar um endereço por você:

```
você ──✗──> banco de dados interno        (a rede bloqueia)
você ──> nosso servidor ──> banco interno  (o servidor está dentro da rede)
```

O alvo clássico é `169.254.169.254`. Em muitas nuvens, esse endereço entrega as credenciais da máquina a quem estiver dentro dela.

### 2.2 Por que conferir antes não basta

A defesa óbvia é perguntar ao DNS para onde o nome vai, conferir e depois chamar. Só que o DNS é do atacante:

```
conferência:  api.evil.com → 93.184.215.14   ✅ é público
conexão:      api.evil.com → 127.0.0.1       ❌ mudou no meio
```

Isso se chama **DNS rebinding**. É um caso de TOCTOU (*time of check to time of use*): o que foi conferido não é o que foi usado. A
solução é perguntar **uma vez** e conectar no **mesmo número** que foi conferido.

### 2.3 O modelo é um usuário não confiável

O modelo costuma respeitar os tipos, mas não há garantia. Ele também pode ser manipulado por um texto que leu. Então conferimos os
valores como se viessem de um formulário público.

### 2.4 Falha também é resposta

Se a data estiver errada, o modelo pode corrigir e tentar de novo, **se souber o que houve**. Por isso o executor não lança erro:
ele sempre devolve um resultado.

| `outcome` | O que aconteceu |
|---|---|
| `ok` | a API respondeu |
| `api_error` | respondeu com erro, como "reserva não encontrada" |
| `invalid_arguments` | o modelo preencheu errado, e nada foi chamado |
| `blocked` | o endereço leva a uma rede interna |
| `redirected` | a API mandou ir para outro endereço |
| `not_text` | veio uma imagem, um PDF ou algo compactado |
| `timeout`, `unreachable` | demorou demais ou não respondeu |

---

## 3. Passo a passo

### 3.1 O porteiro (`app/core/outbound.py`)

O cliente HTTP deixa trocar a peça que abre conexões. A nossa versão confere antes de abrir:

```python
addresses = await self._resolve(host, port)          # pergunta uma vez só
if (host, port) != self._allowed and not all(map(is_public, addresses)):
    raise BlockedAddressError
for address in addresses:
    return await self._network.connect_tcp(address, port, ...)   # conecta no número, não no nome
```

- **`all`, e não `any`:** um endereço interno no meio de públicos já é um truque ou um engano.
- **O certificado ainda é conferido pelo nome.** A biblioteca faz isso depois, sem saber que conectamos pelo número.
- **`self._allowed`:** a pousada, com servidor e porta exatos. O banco, na mesma rede, continua bloqueado.

### 3.2 O que é "público"

`is_public` parece uma linha simples, mas o Python tem surpresas. Para ele, `is_global` é verdadeiro em endereços de multicast, e
também em alguns que escondem um IPv4 dentro de um IPv6. Por isso há mais condições. **Na dúvida, não passa.**

### 3.3 Por que não usar o cliente HTTP comum

O `httpx2` é ótimo para APIs em que confiamos. Aqui, cada conforto dele vira um risco:

| Conforto | Risco |
|---|---|
| Segue redirecionamentos | leva o token para outro servidor |
| Guarda cookies | o cookie de um usuário iria na chamada de outro |
| Usa o proxy do ambiente | a conexão não passaria pelo porteiro |
| Descompacta a resposta | poucos KB viram gigabytes |

Usamos a camada de baixo, `httpcore2`, que não faz nada disso.

### 3.4 Conferir os valores (`app/services/tool_calls.py`)

- `True` é um número em Python. Sem cuidado, "2 pessoas" aceitaria `true`.
- `2.0` vale como inteiro, porque em JSON não há diferença.
- `null` significa "não preenchi". Modelos fazem isso com campos opcionais.
- Todos os problemas voltam **juntos**. Cada nova tentativa é mais uma chamada paga.

### 3.5 Montar o endereço

```python
path = PLACE.sub(lambda place: quote(values[place[1]], safe=""), tool.path)
```

`quote` troca os caracteres especiais. O valor `1?admin=true` vira `1%3Fadmin%3Dtrue`, e continua sendo só um código. Restam três
casos que ele não resolve:

- **`..`** subiria um nível: `/bookings/..` é outro caminho.
- **Vazio:** `/bookings/` costuma listar todas as reservas.
- **Barra:** alguns servidores desfazem o `%2F` e mudam de caminho.

O token entra **por último**. Se um parâmetro tiver o mesmo nome, o token vence.

### 3.6 Limites

- **15 segundos para a chamada inteira.** Um limite por leitura não basta: uma API que manda um byte por segundo nunca o atinge.
- **20 mil caracteres.** O modelo lê tudo, e o usuário paga. São cerca de 5 mil tokens. O resto nem é baixado, e `truncated` avisa.
- **O banco é liberado antes da chamada.** Senão, poucas APIs lentas prenderiam todas as conexões.

### 3.7 O token na resposta

Algumas APIs repetem o pedido na resposta. Por isso o token é trocado por `[token]` antes de o texto chegar ao modelo, e **antes do
corte**, porque meio token não seria reconhecido. Isso protege contra acidentes. Uma API mal-intencionada já tem o token de
qualquer forma.

---

## 4. Como testar

```bash
make check
```

Em <http://localhost:8000/docs>, com a pousada cadastrada na etapa 02, crie a ferramenta de disponibilidade:

```json
{
  "integration_id": "COLE_O_ID_AQUI",
  "name": "check_availability",
  "description": "Consulta os quartos livres entre duas datas, com o preço total. Não faz reservas.",
  "path": "/availability",
  "parameters": [
    {"name": "check_in", "description": "Dia da entrada", "type": "date", "location": "query", "required": true},
    {"name": "check_out", "description": "Dia da saída", "type": "date", "location": "query", "required": true},
    {"name": "guests", "description": "Quantidade de pessoas", "type": "integer", "location": "query", "required": false}
  ]
}
```

Depois, em `POST /agents/{agent_id}/tools/{tool_id}/test`, faça o papel do modelo:

| `arguments` | O que esperar |
|---|---|
| `{"check_in": "2027-01-15", "check_out": "2027-01-17", "guests": 2}` | `ok`: só o Chalé Família, porque é fim de semana |
| `{"check_in": "2027-01-17", "check_out": "2027-01-15"}` | `api_error`: a pousada explica o problema |
| `{"check_in": "15/01/2027"}` | `invalid_arguments`: os dois problemas de uma vez |

Para ver o bloqueio, cadastre uma integração com `https://169.254.169.254` e teste uma ferramenta dela: `blocked`.

---

## 5. Erros comuns / armadilhas

- **Bloquear pelo texto.** `https://2130706433` é `127.0.0.1` escrito como um número só. Confira o destino, não a escrita.
- **Lista do que é proibido.** Sempre falta um. Melhor aceitar só o que é certamente público.
- **Seguir redirecionamentos.** O primeiro endereço passa na conferência, e o segundo leva para dentro.
- **Devolver o erro original.** "Conexão recusada em 172.18.0.2" conta como é a nossa rede.
- **Limite só por leitura.** Veja a seção 3.6.

**O que os defeitos de propósito ensinaram:** de 59, três escaparam na primeira vez por falta de teste. Um deles reaproveitava a
conexão, sem conferir de novo. Outro só aparecia em um texto de letras simples um pouco acima do limite: o teste usava emojis, que ocupam mais bytes.

**Limites conhecidos:**

- Não há limite de chamadas por minuto. Alguém poderia usar o nosso servidor para incomodar outro site.
- A resposta da API é um texto de fora, e pode conter ordens para o modelo. É a injeção de prompt, assunto da Fase 5.
- Os resultados `blocked` e `unreachable` são diferentes. Ajuda quem errou o endereço, mas revela se um nome interno existe.

---

## 6. Perguntas de entrevista

1. **O que é SSRF e como você se protege?**
   É usar o servidor para alcançar endereços internos. Resolvo o nome uma vez, aceito só IPs públicos, conecto no mesmo IP que
   conferi e não sigo redirecionamentos. Em produção, somo uma regra de rede.
2. **O que é DNS rebinding?**
   O DNS responde um IP público para a conferência e um interno para a conexão. Por isso as duas precisam usar a mesma resposta.
3. **Por que validar os argumentos se o modelo recebeu um JSON Schema?**
   Porque o schema orienta, mas nem sempre garante. E o modelo pode ter sido manipulado.
4. **O que você devolve ao modelo quando a ferramenta falha?**
   Uma mensagem clara, para ele corrigir ou explicar à pessoa. Sem detalhes internos nem credenciais.
5. **Por que limitar o tamanho da resposta?**
   Ela vira tokens de entrada, com custo e espaço no contexto. E uma resposta sem fim esgotaria a memória.

---

## 7. Para ir além

- Leia o [guia de SSRF da OWASP](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html).
- **Desafio:** troque `all` por `any` em `outbound.py`, rode `uv run pytest tests/unit/test_outbound.py` e veja qual teste percebe.
- **Próxima etapa:** entregar as ferramentas ao Claude e deixar que ele decida quando chamar.
