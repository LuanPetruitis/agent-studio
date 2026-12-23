# ADR 007 — Conversas só com a chave do dono do agente

- **Status:** aceita
- **Data:** 2026-12-23
- **Fase:** 1.5

## Contexto

Até a Etapa 07, toda conversa usava a `ANTHROPIC_API_KEY` do servidor. Com várias contas, qualquer pessoa
gastaria o dinheiro de quem hospeda o sistema. O plano previa manter essa chave só para desenvolvimento.

## Opções consideradas

| | Só a chave do usuário | Chave do servidor como reserva | Reserva só em desenvolvimento |
|---|---|---|---|
| Quem paga | sempre o dono do agente | às vezes o servidor, sem aviso | depende do ambiente |
| Se a pessoa remove a chave | para na hora | continua, com outra chave | depende do ambiente |
| Caminhos a testar | um | dois | dois |

## Decisão

- Não existe mais chave do servidor, nem em desenvolvimento.
- O modelo define o provedor por uma tabela escrita à mão (`app/llm/catalog.py`), nunca pelo começo do nome.
- A chave é lida e conferida **antes** de reservar a conversa. Se faltar, a API responde 409.
- Cada resposta abre um cliente do provedor e o fecha no fim.
- A tela mostra todos os modelos e avisa quando falta a chave, em vez de esconder os que não têm.

## Consequências

- ➕ Um gasto nunca cai na conta errada, e remover a chave tem efeito na mensagem seguinte.
- ➕ O código que roda no computador é o mesmo que rodará em produção.
- ➖ Quem baixa o projeto precisa criar conta e cadastrar uma chave antes da primeira conversa.
- ➖ Cada mensagem abre uma conexão nova com o provedor, o que acrescenta uma pequena espera.
