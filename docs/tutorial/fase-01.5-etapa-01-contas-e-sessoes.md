# Fase 1.5 · Etapa 01 — Contas e sessões

## 1. Objetivo

Permitir criar conta, entrar e sair. Só no backend: as telas vêm na Etapa 03, e a separação dos dados, na 02.

**O que você vai aprender:** como guardar senhas, o que é uma sessão e como um site malicioso tenta usar a
sua.

---

## 2. Conceitos

### 2.1 Autenticação e autorização

- **Autenticação:** quem é você? É esta etapa.
- **Autorização:** o que você pode ver? É a próxima.

### 2.2 Hash não é criptografia

| | Hash | Criptografia |
|---|---|---|
| Dá para voltar ao original | não | sim, com a chave |
| Usamos para | senhas | chaves de API (Etapa 04) |

Não precisamos **saber** a senha, só conferir se é a mesma. Já a chave da OpenAI precisa ser lida de volta
para fazer a chamada.

### 2.3 Por que o hash da senha é lento

Se o banco vazar, o atacante testa senhas comuns contra cada hash. Com SHA-256, uma placa de vídeo testa
bilhões por segundo. O **Argon2** gasta tempo e 64 MB de memória em cada tentativa. Para você, são alguns
milissegundos; para o atacante, o ataque deixa de valer a pena.

O **salt**, um valor aleatório por senha, faz duas pessoas com a mesma senha terem hashes diferentes.

### 2.4 Sessão

O HTTP não lembra de nada entre dois pedidos, como o modelo de linguagem. Depois do login, o servidor
entrega um código aleatório, o navegador o devolve em cada pedido, e o servidor procura de quem ele é.

---

## 3. Passo a passo

### 3.1 Tabelas `users` e `user_sessions`

- O e-mail é único e sempre minúsculo, garantido pelo banco.
- Cada usuário tem um `workspace_id` único: um espaço por pessoa.
- `user_sessions` guarda o **hash** do token. Ler a tabela não permite entrar como ninguém.

Para o token basta SHA-256, que é rápido: ninguém adivinha 256 bits aleatórios. A lentidão protege coisas
que pessoas inventam.

### 3.2 `core/passwords.py`

- O cálculo roda em uma **thread**. No laço principal, cada login congelaria todos os outros pedidos.
- No máximo quatro por vez, porque cada um usa 64 MB.
- `NFKC`: um "ç" pode chegar como um ou dois caracteres, conforme o teclado. Sem normalizar, a mesma senha
  falharia em outro computador.

### 3.3 `services/auth.py`

**Cadastro.** A primeira conta herda o espaço padrão, com os agentes que já existem. Uma trava impede que
duas contas simultâneas fiquem com ele. Quem decide se o e-mail já existe é o banco, na hora de gravar.

**Login.** E-mail desconhecido e senha errada dão a **mesma resposta** e levam o **mesmo tempo**. Quando o
e-mail não existe, comparamos com um hash falso. Medimos 28 ms nos dois casos.

**Atualização do hash.** Se os parâmetros recomendados mudarem, o hash é refeito no próximo login, o único
momento em que temos a senha.

### 3.4 O cookie

| Atributo | Protege contra |
|---|---|
| `HttpOnly` | script injetado que tenta ler a sessão |
| `SameSite=Strict` | outro site que faz pedidos em seu nome |
| `Secure` (em produção) | alguém lendo a rede sem HTTPS |

### 3.5 `core/origin.py`: a segunda barreira

O ataque **CSRF** é um site malicioso que manda seu navegador fazer um pedido ao nosso, com o seu cookie.

O CORS **não** impede isso: ele esconde a resposta, mas o pedido é executado. Por isso, todo pedido que muda
algo e vem de uma origem desconhecida recebe 403.

### 3.6 Um vazamento evitado

O FastAPI, ao recusar um campo, repete na resposta o valor enviado. Para uma senha curta demais, a resposta
traria a senha. O tratador de erros agora remove esse campo.

---

## 4. Como testar

```bash
make check-backend
```
Esperado: **185 testes passando**.

Em <http://localhost:8000/docs>, use `POST /auth/signup` e depois `GET /auth/me`.

> **Atenção:** a primeira conta criada fica com os seus agentes e conversas atuais. Use o seu e-mail e uma
> senha que você vá lembrar: ainda não há recuperação.

Quatorze defeitos injetados: 13 pegos de primeira. O outro, calcular o hash sem thread, passou porque o
teste media errado, e foi corrigido.

---

## 5. Erros comuns / armadilhas

- **Guardar a senha criptografada.** Quem tiver a chave lê todas.
- **Dizer "este e-mail não existe" no login.** Entrega quem tem conta. O **cadastro** ainda revela isso; só a
  confirmação por e-mail resolve.
- **Exigir símbolo e trocar a senha todo mês.** Leva a `Senha@123`. Tamanho protege mais.
- **Guardar o token em `localStorage`.** Qualquer script da página lê.
- **Sair só apagando o cookie.** Uma cópia dele continuaria valendo.
- **Ainda não há limite de tentativas.** Não abra para a internet antes disso.

---

## 6. Perguntas de entrevista

**1. Como você guarda senhas?**
Com um hash lento e com salt, como Argon2id, fora do laço de eventos. Nunca em texto nem criptografadas.

**2. JWT ou sessão no servidor?**
O JWT evita a consulta ao banco, mas não pode ser cancelado antes de expirar. Escolhi sessão porque a
plataforma guarda chaves pagas e o acesso precisa acabar na hora.

**3. O que é CSRF e como se proteger?**
Outro site usa o cookie do usuário para agir por ele. `SameSite`, conferência da origem e, em alguns casos,
tokens.

**4. CORS protege a API?**
Não. Ele controla quais páginas **leem** a resposta no navegador. O pedido chega do mesmo jeito.

**5. O que é um ataque de tempo no login?**
Medir a demora da resposta para descobrir quais e-mails existem. Evita-se fazendo o mesmo trabalho nos dois
casos.

---

## 7. Para ir além

- Leia o *Password Storage Cheat Sheet* e o *Session Management Cheat Sheet*, da OWASP.
- Pesquise **passkeys**, que substituem a senha por uma chave guardada no aparelho.
- Pense em como limitar tentativas sem deixar alguém bloquear a conta de outra pessoa.
