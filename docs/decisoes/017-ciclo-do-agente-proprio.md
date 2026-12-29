# ADR 017 — O ciclo do agente é nosso, e o turno do modelo volta intacto

- **Status:** aceita
- **Data:** 2026-12-29
- **Fase:** 3

## Contexto

Um agente é um laço: o modelo pede uma ferramenta, o sistema executa, devolve o resultado e o modelo continua. Alguém precisa
controlar esse laço, limitar o custo e atender três provedores.

## Opções consideradas

| | Executor pronto do SDK | Framework de agentes | **Laço próprio** |
|---|---|---|---|
| Mesmo código para Claude, ChatGPT e Gemini | ❌ | ✅ | ✅ |
| Controle de limite, custo e parada | parcial | parcial | ✅ |
| Pedir confirmação no meio (etapa 08) | trabalhoso | depende | ✅ |
| Aprender como um agente funciona | ❌ | ❌ | ✅ |
| Código para manter | pouco | pouco | cerca de 100 linhas |

## Decisão

- `app/services/agent_loop.py` tem o laço e não conhece nenhum provedor. Cada adaptador traduz o próprio formato.
- **O turno do modelo é opaco.** Ele traz raciocínio criptografado, que precisa voltar igual. O laço guarda e devolve, sem abrir.
- **O pedido só cresce no fim.** Instruções, ferramentas e mensagens anteriores nunca mudam no meio de uma resposta.
- Limites: 5 rodadas por resposta e 5 chamadas por rodada. Depois da quinta, o pedido vai com `tool_choice: none` e um aviso dentro
  do último resultado.
- A mensagem guarda as chamadas feitas (`tool_calls`, JSONB), com até 2.000 caracteres de cada resultado.

## Consequências

- ➕ ChatGPT e Gemini (etapa 05) só precisam de um adaptador.
- ➖ Cada rodada reenvia tudo o que veio antes. Cinco rodadas custam bem mais que cinco vezes uma pergunta curta.
- ➖ Os resultados não entram no histórico. Na pergunta seguinte, o modelo lembra do que **escreveu**, não do que leu, e pode chamar de
  novo.
- ➖ O fuso horário é um só para toda a instalação (`TIMEZONE`, padrão `America/Sao_Paulo`).
