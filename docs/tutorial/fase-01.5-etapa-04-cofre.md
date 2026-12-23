# Fase 1.5 · Etapa 04 — O cofre de chaves

## 1. Objetivo

Guardar as chaves de API dos usuários (Claude, ChatGPT e Gemini) de um jeito que uma cópia do banco não
sirva para nada.

**O que você vai aprender:** a diferença entre hash e criptografia, o que é criptografia autenticada, onde
guardar a chave-mestra e como trocá-la.

A tela para cadastrar as chaves é a Etapa 05. Aqui construímos o que fica por baixo dela.

---

## 2. Conceitos

### 2.1 Hash ou criptografia?

| | Hash (senha) | Criptografia (chave de API) |
|---|---|---|
| Dá para voltar ao original? | não | sim, com a chave-mestra |
| Por que serve | só precisamos **comparar** | precisamos **enviar** ao provedor |

Se der para usar hash, use: o segredo que você não consegue ler também não vaza. A chave de API não permite
isso, porque a cada mensagem o provedor precisa receber a original.

### 2.2 A chave-mestra fica fora do banco

Criptografar e guardar a chave-mestra na mesma tabela é trancar a porta e deixar a chave na fechadura. A
nossa fica em `VAULT_KEYS`, no `.env`. Quem copia só o banco vê bytes sem sentido.

**O que isso não resolve:** quem invade o servidor da API tem o banco *e* a chave-mestra. O cofre protege
contra backup vazado, consulta indevida e injeção de SQL, não contra a máquina tomada.

### 2.3 Criptografia autenticada (AES-256-GCM)

Esconder não basta. Alguém com acesso de escrita ao banco poderia alterar o conteúdo sem conseguir ler. O
modo GCM junta ao resultado uma **etiqueta de autenticidade**: um bit diferente, e a leitura é recusada.

Ele usa um **nonce**, um número que nunca pode se repetir com a mesma chave. Não é segredo e fica salvo junto.

### 2.4 Dados associados: a chave presa ao dono

Imagine que Bob consiga escrever no banco. Ele copia o conteúdo criptografado da Ana para a própria linha e
conversa com o agente dele: o sistema abriria a chave da Ana e **ela** pagaria a conta.

O GCM aceita um texto extra que não é guardado, mas é exigido na leitura. Usamos o dono e o provedor. Na
linha do Bob, o texto é outro, e a leitura falha.

---

## 3. Passo a passo

### 3.1 O cofre: `app/core/vault.py`

```python
def encrypt(self, secret: str, place: str) -> bytes:
    nonce = secrets.token_bytes(NONCE_BYTES)
    return nonce + self._ciphers[0].encrypt(nonce, secret.encode(), place.encode())
```
- `secrets.token_bytes(12)`: um nonce aleatório novo por gravação.
- `self._ciphers[0]`: grava sempre com a **primeira** chave-mestra.
- `place`: o texto extra da seção 2.4.
- O nonce vai na frente do resultado, para a leitura saber onde achá-lo.

A leitura tenta cada chave-mestra e, se nenhuma servir, levanta `UnreadableSecretError`.

### 3.2 A configuração: `app/core/config.py`

`VAULT_KEYS` é conferida **quando a API liga**: cada chave precisa ter 32 bytes em base64. Uma frase como
`minha-senha` impede a partida, com uma mensagem que não mostra o valor. Descobrir isso quando o primeiro
usuário salvasse uma chave seria tarde.

### 3.3 A tabela: `provider_keys`

| Coluna | Papel |
|---|---|
| `workspace_id` + `provider` | chave primária: uma chave por provedor, por usuário |
| `encrypted_key` | nonce + conteúdo + etiqueta |
| `last_four` | os 4 últimos caracteres, a única parte mostrada de novo |
| `saved_at` | quando foi salva |

O banco recusa um `last_four` que não tenha 4 caracteres. Se um erro no código tentasse gravar a chave
inteira ali, a gravação falharia.

### 3.4 O serviço: `app/services/provider_keys.py`

- `save_key` usa `INSERT ... ON CONFLICT DO UPDATE`: criar e substituir são um comando só. Dois cliques ao
  mesmo tempo não misturam o conteúdo de uma chave com os 4 caracteres da outra.
- `list_keys` nem busca o conteúdo criptografado: a lista não precisa dele.
- `read_key` é a **única** função que devolve a chave, dentro de um `SecretStr`. Um `print` acidental mostra
  `**********`.
- `_clean` tira espaços das pontas e recusa quebras de linha no meio. A chave viaja em um cabeçalho HTTP, e
  uma quebra de linha permitiria inserir outro cabeçalho.

### 3.5 A chave-mestra nasce sozinha: `make vault-key`

O `make up` cria a `VAULT_KEYS` no `.env` se ela não existir, e nunca troca uma que já esteja lá.

---

## 4. Como testar

```bash
make check-backend
```
Esperado: **223 testes passando**, 34 deles do cofre.

Dezessete defeitos injetados, como nonce fixo, dono ignorado e filtro esquecido: todos pegos.

---

## 5. Erros comuns / armadilhas

- **Perder a `VAULT_KEYS`.** As chaves salvas ficam ilegíveis e cada usuário precisa cadastrar de novo.
  Guarde uma cópia em um gerenciador de senhas, longe do backup do banco.
- **Trocar a `VAULT_KEYS` de uma vez.** Use `VAULT_KEYS=<nova>,<antiga>`. A nova grava, e as duas leem.
- **Remover a antiga cedo demais.** O que foi salvo com ela só passa para a nova quando o usuário salva de
  novo. Ainda não há um comando que regrave tudo.
- **Usar uma frase como chave-mestra.** Frases são fáceis de adivinhar. Use bytes aleatórios.
- **Inventar a própria criptografia.** Usamos a biblioteca `cryptography`; nosso código só escolhe o que
  prender a quê.

---

## 6. Perguntas de entrevista

**1. Por que a senha tem hash e a chave de API tem criptografia?**
A senha só é comparada. A chave precisa ser enviada ao provedor, então temos que recuperar o original.

**2. O que a criptografia autenticada acrescenta?**
Detecta alteração. Sem ela, dá para mudar o conteúdo sem ler, e o sistema usaria o resultado.

**3. Para que servem os dados associados (AAD)?**
Prendem o conteúdo a um contexto. Aqui, impedem usar a chave de um usuário na linha de outro.

**4. O que acontece se o banco vazar? E se o servidor for invadido?**
Só o banco: as chaves continuam ilegíveis, menos os 4 últimos caracteres. O servidor: o invasor também tem a
chave-mestra, e a resposta é revogar as chaves nos provedores.

**5. Como trocar a chave-mestra sem parar o sistema?**
Aceitar duas ao mesmo tempo, gravar com a nova, regravar o que é antigo e só então remover a velha.

---

## 7. Para ir além

- Pesquise *envelope encryption* e serviços como AWS KMS, em que a chave-mestra nunca sai do serviço.
- Escreva um comando que regrave tudo com a chave-mestra nova.
- Leia por que repetir um nonce no AES-GCM é tão grave.
