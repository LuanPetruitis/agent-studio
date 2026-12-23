# ADR 005 — Sessão no servidor, com cookie

- **Status:** aceita
- **Data:** 2026-12-23
- **Fase:** 1.5, impacta tudo que depende de quem está usando

## Contexto

Depois do login, cada pedido precisa provar quem o faz. A plataforma vai guardar chaves de API pagas, então
é preciso poder encerrar um acesso **na hora**.

## Opções consideradas

| | JWT no navegador | Sessão no servidor (cookie) | Serviço externo (Auth0, Clerk) |
|---|---|---|---|
| Encerrar na hora | ❌ vale até expirar | ✅ apaga a linha | ✅ |
| Consulta ao banco por pedido | não | sim, uma, pela chave primária | depende |
| Exposto a script injetado | sim, se em `localStorage` | não, com `HttpOnly` | depende |
| Aprendizado | médio | alto | baixo |
| Custo e dependência | nenhum | nenhum | sim |

## Decisão

- O token tem 256 bits aleatórios. O banco guarda só o **hash** dele.
- O cookie é `HttpOnly`, `SameSite=Strict` e, em produção, `Secure`. Dura 30 dias.
- Pedidos que mudam algo e vêm de outra origem são recusados, como segunda barreira.
- A senha passa por Argon2id. O mínimo é de 12 caracteres, sem exigir símbolos.
- A primeira conta criada fica com os dados que já existiam.

## Consequências

- ➕ Sair encerra a sessão de verdade, mesmo que alguém tenha copiado o cookie.
- ➕ Quem lê o banco não consegue usar o que encontrar para entrar.
- ➖ Uma consulta a mais por pedido.
- ➖ Página e API precisam ficar no mesmo site (`app.exemplo.com` e `api.exemplo.com`, por exemplo).
- ➖ Ainda faltam limite de tentativas, confirmação de e-mail e recuperação de senha. São obrigatórios antes
  de abrir para a internet.
