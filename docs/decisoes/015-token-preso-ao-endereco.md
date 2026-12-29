# ADR 015 — Integração separada da ferramenta, com o token preso ao endereço

- **Status:** aceita
- **Data:** 2026-12-29
- **Fase:** 3

## Contexto

O agente vai chamar APIs com um token cadastrado pelo usuário. Uma mesma API costuma ter várias operações, e o token não pode ir
para o servidor errado nem aparecer para o modelo.

## Opções consideradas

| | Token em cada ferramenta | Tabela de segredos do usuário | **Integração: endereço + token** |
|---|---|---|---|
| Três operações da mesma API | digita três vezes | digita uma vez | digita uma vez |
| Trocar um token vencido | em cada ferramenta | em um lugar | em um lugar |
| Sabe para onde o token pode ir | sim | não | ✅ sim |

## Decisão

- **`integrations`** guarda o endereço e o token criptografado. **`tools`** guarda uma operação: nome, descrição, caminho e
  parâmetros.
- O endereço entra na criptografia, como o "lugar" do cofre. Se alguém mudar o servidor, até direto no banco, o token não abre.
- Editar sem enviar o token mantém o atual, **desde que o servidor seja o mesmo**. Outro servidor exige digitar de novo.
- Só `https://`. A exceção é a API de demonstração, e só em desenvolvimento.
- O modelo recebe apenas nome, descrição e o formato dos parâmetros.
- As duas tabelas pertencem ao agente. Uma chave estrangeira dupla impede uma ferramenta de usar o token de outro agente.

## Consequências

- ➕ A importação de OpenAPI (etapa 09) cria uma integração e várias ferramentas, com um token só.
- ➖ São dois cadastros em vez de um. A tela da etapa 06 precisa esconder essa complexidade.
- ➖ Dois agentes que usam a mesma API precisam de duas integrações.
- ➖ Um nome público ainda pode apontar para um endereço interno. Isso só se descobre na hora da chamada, e é assunto da etapa 03.
