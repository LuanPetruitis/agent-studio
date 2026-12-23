# ADR 002 — Versões imutáveis da configuração do agente

- **Status:** aceita
- **Data:** 2026-12-22
- **Fase:** 1, impacta as Fases 4 (evals) e 6 (observabilidade)

## Contexto

O comportamento de um agente depende do prompt, do modelo e do effort. Mudar uma frase do prompt pode
melhorar um caso e piorar outros. Precisamos responder a duas perguntas:

- Qual configuração gerou esta resposta de ontem?
- A versão 5 é melhor que a 4?

## Opções consideradas

| | Sobrescrever a linha | Tabela de auditoria | Versões imutáveis |
|---|---|---|---|
| Reproduzir uma resposta antiga | ❌ | trabalhoso (reconstruir por data) | ✅ direto pelo id |
| Comparar versões nos evals | ❌ | difícil | ✅ |
| Voltar atrás | ❌ | copiar de volta | ✅ nova versão com o conteúdo antigo |
| Complexidade | baixa | média | média |

## Decisão

- `agents` guarda a identidade; `agent_versions` guarda tudo que muda o comportamento.
- Cada edição da configuração **insere** uma versão. Um gatilho no banco recusa qualquer `UPDATE`.
- `agents.current_version_id` é obrigatório e aponta para a versão em uso. Uma chave estrangeira
  composta garante que ela é do próprio agente.
- Restaurar **cria uma versão** com a configuração antiga, como o `git revert`.

> **Revisão em 2026-12-23 (Etapa 08):** a ideia original era trocar o ponteiro para a versão antiga. O
> número da próxima versão é o da atual mais um, então a edição seguinte repetiria um número existente.
> Também não ficaria registro de que houve uma volta.

## Consequências

- ➕ Conversas e evals apontam para o id exato da versão usada.
- ➕ A regra vale também para scripts e consultas manuais, não só para a API.
- ➖ Agente e primeira versão nascem na mesma transação, com chave verificada só no `commit`.
- ➖ Uma migration que precise preencher uma coluna nova em versões antigas terá de desativar o
  gatilho durante a operação, ou usar um valor padrão na criação da coluna.
