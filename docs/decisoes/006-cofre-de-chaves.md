# ADR 006 — Cofre: chaves criptografadas pela aplicação

- **Status:** aceita
- **Data:** 2026-12-23
- **Fase:** 1.5, e reaproveitada na Fase 3 (tokens das ferramentas)

## Contexto

Cada usuário cadastra a própria chave de API, que é paga. O backend precisa da original para chamar o
provedor, então um hash não serve.

## Opções consideradas

| | AES-GCM na aplicação | Fernet na aplicação | `pgcrypto` no Postgres | Serviço de KMS |
|---|---|---|---|---|
| O banco vê o segredo | não | não | sim, e a chave-mestra também | não |
| Prende o segredo ao dono | sim (AAD) | não | não | sim |
| Custo e dependência | nenhum | nenhum | nenhum | conta em nuvem |
| Chave-mestra | no ambiente | no ambiente | passa pelas consultas | nunca sai do serviço |

## Decisão

- AES-256-GCM, com a biblioteca `cryptography` e um nonce aleatório por gravação.
- O conteúdo fica preso ao espaço de trabalho e ao provedor.
- A chave-mestra fica em `VAULT_KEYS`, fora do banco. Aceita mais de uma: a primeira grava, todas leem.
- Uma chave-mestra inválida impede a API de ligar. Sem nenhuma, a API liga, mas não salva chaves.
- A tabela é ligada ao `workspace_id`, e não ao usuário como no plano inicial, para usar o mesmo filtro de
  isolamento de todo o resto.

## Consequências

- ➕ Uma cópia do banco não revela as chaves, nem permite usar a de outra pessoa.
- ➕ O mesmo cofre servirá para os tokens das ferramentas.
- ➖ Perder a `VAULT_KEYS` significa pedir que todos cadastrem as chaves de novo.
- ➖ Quem invade o servidor da API lê tudo. Um KMS reduziria esse risco e fica para quando houver nuvem.
- ➖ Trocar a chave-mestra por completo exige regravar o que é antigo, e ainda não há comando para isso.
