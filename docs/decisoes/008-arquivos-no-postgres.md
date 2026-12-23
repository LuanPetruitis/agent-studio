# ADR 008 — Arquivos guardados no Postgres

- **Status:** aceita
- **Data:** 2026-12-23
- **Fase:** 2

## Contexto

O agente vai consultar documentos enviados pelo usuário. O original precisa ficar guardado: se a extração ou a
divisão em trechos melhorar, dá para reprocessar sem pedir o arquivo de novo.

## Opções consideradas

| | Coluna no Postgres | Pasta no servidor | Armazenamento de objetos (S3) |
|---|---|---|---|
| Serviços a operar | nenhum novo | um volume | mais um |
| Salvar e excluir junto com os dados | mesma transação | dois passos, podem divergir | dois passos |
| Backup | um só | dois | dois |
| Risco com o nome do arquivo | não existe caminho | precisa de cuidado | menor |
| Arquivos grandes e muito volume | ruim | bom | o melhor |

## Decisão

Guardar o conteúdo em uma coluna `bytea`, com até 10 MB por arquivo e 50 arquivos por agente.

## Consequências

- ➕ Excluir um documento, ou o agente, apaga o arquivo junto. Não sobra arquivo órfão.
- ➖ O banco e o backup crescem: um agente cheio ocupa até 500 MB.
- ➖ O arquivo inteiro passa pela memória do backend. Por isso o limite é baixo.
- O conteúdo nunca é carregado por acidente: o modelo exige pedir a coluna de forma explícita.
- **Quando rever:** arquivos maiores que 10 MB, download frequente ou backup lento. Aí o conteúdo vai para um
  armazenamento de objetos, e a tabela guarda só o endereço.
