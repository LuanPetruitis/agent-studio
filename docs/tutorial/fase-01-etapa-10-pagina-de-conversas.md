# Fase 1 · Etapa 10 — Página de conversas

## 1. Objetivo

Separar **montar** o agente de **conversar** com ele: uma página lista as conversas, e você reabre
qualquer uma para continuar.

**O que você vai aprender:** como listar sem baixar tudo, por que "continuar" já funcionava sem código
novo no modelo e como não misturar dados ao trocar de filtro.

---

## 2. Conceitos

### 2.1 Retomar uma conversa com um LLM

O modelo não lembra de nada (Etapa 04). Quem lembra é o banco: a cada mensagem enviamos o histórico de
novo. Por isso, continuar uma conversa de ontem é igual a continuar a de agora: a mesma chamada, com as
mesmas mensagens.

Restam dois cuidados que já existiam:

- **A versão:** a conversa segue com a configuração com que começou (ADR 003). A tela avisa se o agente
  já mudou.
- **O tamanho:** só as últimas 40 mensagens vão para o modelo. As outras aparecem na tela, mas ele não
  as vê.

### 2.2 Uma lista não precisa de tudo

| | Baixar as conversas inteiras | Um resumo de cada (nosso) |
|---|---|---|
| 100 conversas longas | muitos megabytes | poucos kilobytes |
| Quem calcula | a tela | o banco |

---

## 3. Passo a passo

### 3.1 Backend: `GET /conversations`

Com `?agent_id=…`, só as de um agente. A consulta junta três coisas:

```python
totals = select(
    Message.conversation_id,
    func.count(),
    func.max(Message.created_at),
).group_by(Message.conversation_id).subquery()
```
- Os **totais** de cada conversa: quantas mensagens e quando foi a última.
- A **primeira pergunta** (`position == 1`), cortada em 120 caracteres, vira o título.
- O **agente** e a versão. É o agente que garante o isolamento: `Agent.workspace_id == workspace_id`.

Uma só consulta traz tudo. Buscar o título de cada conversa em separado seria o problema **N+1**: 100
conversas, 101 consultas.

Conversas sem mensagens ficam de fora, porque não há nada para reabrir.

### 3.2 As páginas

| Endereço | O que mostra |
|---|---|
| `/conversations` | todas, com filtro por agente |
| `/conversations/{id}` | uma conversa, com as outras do mesmo agente ao lado |
| `/agents/{id}/chat` | uma conversa nova, com as anteriores ao lado |

O componente `Chat` é o mesmo do playground. Ele ganhou `initial`, a conversa a continuar, e
`onConversation`, que avisa a página para atualizar a lista.

### 3.3 Trocar de filtro sem misturar

Ao escolher outro agente, a lista antiga ainda está na memória até a nova chegar. Mostrar as conversas do
Doutor com "Bia" selecionada seria errado. Guardamos **de quem** é cada lista:

```ts
loaded?.agentId === agentId ? loaded.conversations : null
```

### 3.4 "Nova conversa" precisa ser nova

O Next.js mantém as telas anteriores vivas (Etapa 06). Sem cuidado, "Nova conversa" reabriria a última.
O `bfcacheId` muda quando um **link** abre a página e continua igual com o botão **voltar**. Usado como
`key`, ele dá o comportamento esperado nos dois casos.

---

## 4. Como testar

```bash
make check
```
Esperado: **156 testes no backend** e **99 no frontend**.

Na tela, com `make up`:

1. Em **Conversas**, abra uma antiga e continue. O agente lembra do que foi dito.
2. Clique em **Nova conversa** e pergunte algo. Ela entra na lista ao lado.
3. Filtre por agente.

Quinze defeitos injetados: 14 pegos de primeira. O outro era a mistura da seção 3.3, e o teste foi
reforçado com uma resposta que demora.

---

## 5. Erros comuns / armadilhas

- **Esquecer o isolamento na lista.** Proteger `/conversations/{id}` não protege `/conversations`.
- **Consultar o título dentro de um laço.** É o N+1.
- **Ordenar pela criação.** A conversa que você acabou de continuar sumiria no fim da lista.
- **São as 100 mais recentes.** Ainda não há "carregar mais".
- **Recarregar uma conversa nova abre outra em branco.** A anterior está na lista ao lado.

---

## 6. Perguntas de entrevista

**1. Como um chatbot retoma uma conversa antiga?**
O histórico fica salvo e é reenviado ao modelo a cada mensagem. O modelo não guarda estado.

**2. O que fazer quando a conversa fica grande demais?**
Limitar às mensagens recentes, resumir as antigas ou buscar só os trechos relevantes. Cada opção troca
memória por custo.

**3. O que é o problema N+1?**
Uma consulta para a lista e mais uma para cada item. Resolve-se com `JOIN` ou uma busca em lote.

**4. Como testar que um cliente não vê dados de outro?**
Criando dados em um espaço e consultando como outro, em **cada** rota, inclusive nas listas.

---

## 7. Para ir além

- Leia sobre paginação por cursor e por que ela é mais segura que `OFFSET` em listas que mudam.
- Peça a um modelo barato um título melhor que a primeira pergunta e calcule quanto custaria.
- Rode `EXPLAIN ANALYZE` na consulta e veja quais índices ela usa.
