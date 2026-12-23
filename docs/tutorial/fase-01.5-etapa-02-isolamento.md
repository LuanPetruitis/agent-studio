# Fase 1.5 · Etapa 02 — Isolamento por usuário

## 1. Objetivo

Fazer cada pessoa ver só os próprios agentes e conversas, e provar isso em **todas** as rotas.

**O que você vai aprender:** autorização, o defeito mais comum em APIs e como escrever um teste que protege
o que ainda nem existe.

---

## 2. Conceitos

### 2.1 IDOR, o defeito mais comum em APIs

Bob está conectado e troca o id no endereço pelo de um agente da Ana. Se a API só confere **se** ele está
conectado, e não **de quem** é o agente, entrega tudo. O nome é IDOR, ou *Broken Object Level
Authorization*, e é o primeiro item da lista da OWASP para APIs.

Um id difícil de adivinhar ajuda, mas não protege: ids aparecem em links, prints e históricos.

### 2.2 Multi-tenant: onde fica a separação

| | Um banco por cliente | Coluna `workspace_id` (nosso) | Row-Level Security do Postgres |
|---|---|---|---|
| Isolamento | muito forte | depende de cada consulta | o banco garante |
| Operação | cara | simples | média |
| Risco | esquecer de migrar um | esquecer um filtro | configurar errado |

Escolhemos a coluna, com um teste que cobre o risco dela.

---

## 3. Passo a passo

### 3.1 Uma porta só

```python
async def get_workspace_id(user: CurrentUserDep) -> UUID:
    return user.workspace_id
```
É a **única mudança de regra**. Desde a Fase 1, toda consulta já filtrava por espaço de trabalho, que era
sempre o mesmo. Agora ele vem de quem está conectado, e quem não está recebe 401.

### 3.2 404, e não 403

Responder "proibido" confirmaria que aquele agente existe. Para Bob, o agente da Ana simplesmente não
existe. Pelo mesmo motivo, os dois podem ter um agente com o endereço `bot`: receber `bot-2` revelaria que
alguém já usa o nome.

### 3.3 O teste que protege rotas futuras

```python
def private_routes(app):
    return [(method, path) for path, operations in app.openapi()["paths"].items() ... ]
```
O teste não tem uma lista de rotas escrita à mão: ele lê a da própria API. Se alguém criar uma rota e
esquecer o login, ela entra sozinha no teste e **falha**. Para ser pública, precisa ser declarada em
`PUBLIC`, de propósito.

São duas verificações:

1. Sem conta, toda rota privada responde 401, e o modelo não é chamado.
2. Com duas contas reais, Bob recebe 404 em tudo da Ana, e **nada dela muda**.

---

## 4. Como testar

```bash
make check-backend
```
Esperado: **189 testes passando**.

Cinco defeitos injetados, um filtro removido por vez: todos pegos.

---

## 5. Erros comuns / armadilhas

- **Proteger a página e esquecer a lista.** Ou o contrário.
- **Receber o `workspace_id` do navegador.** Bob enviaria o da Ana. Ele vem sempre da sessão.
- **Esconder o botão na tela e achar que protegeu.** A API pode ser chamada direto.
- **Testar só com um usuário.** O defeito é invisível.

---

## 6. Perguntas de entrevista

**1. Qual a diferença entre 401, 403 e 404 aqui?**
401: não sei quem você é. 403: sei, mas você não pode. 404: usado no lugar do 403 para não revelar que o
recurso existe.

**2. Como evitar IDOR?**
Toda consulta filtra pelo dono, que vem da sessão, e um teste percorre todas as rotas com dois usuários.

**3. Coluna de tenant ou Row-Level Security?**
A coluna é simples e portável, mas depende de disciplina. A RLS faz o banco garantir, com mais configuração.
Dá para usar as duas.

---

## 7. Para ir além

- Leia o *OWASP API Security Top 10*.
- Experimente a Row-Level Security em uma tabela e veja como passar o usuário para a conexão.
- Na Fase 2, os trechos de documentos também precisam deste filtro: um RAG que vaza é um IDOR com IA.
