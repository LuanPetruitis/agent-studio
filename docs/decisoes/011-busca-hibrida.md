# ADR 011 — Busca híbrida: significado mais palavras

- **Status:** aceita
- **Data:** 2026-12-23
- **Fase:** 2

## Contexto

A busca por vetores entende sinônimos, mas confunde códigos quase iguais, como E-4027 e E-4072. A busca por palavras faz
o contrário. É preciso juntar as duas.

## Opções consideradas

Acerto em 1º lugar, com 372 textos: 48 perguntas por significado, 24 com códigos e nomes, e 60 sobre um catálogo de 300
códigos de erro.

| | Significado | Códigos e nomes | Catálogo |
|---|---|---|---|
| Só vetores | 69% | 88% | 87% |
| Só palavras | 2% | 92% | 100% |
| RRF (soma das posições nas duas listas) | 21% | 92% | 95% |
| **Significado + 0,1 × parte da pergunta escrita no trecho** | **67%** | **92%** | **100%** |

O RRF é a receita mais comum. Aqui ele piorou: uma lista que só achou uma palavra comum pesa tanto quanto uma que achou
o código exato.

Para o índice vetorial, medimos a comparação com **todos** os trechos do agente:

| Trechos do agente | Tempo da busca vetorial |
|---|---|
| 1.000 | 13 ms |
| 10.000 | 41 ms |
| 30.000 | 100 ms |

A busca completa, com palavras e pela API, leva 0,17 s com 10 mil trechos.

## Decisão

- Pontuação: `semelhança + 0,1 × palavras`. "Palavras" vai de 0 a 1, e as raras valem mais (IDF).
- Uma consulta SQL faz tudo, sem índice aproximado.
- O Postgres corta as palavras: sem acento, sem terminação e sem palavras vazias. Hífen e barra viram espaço.
- `POST /agents/{id}/documents/search` mostra os trechos e o motivo de cada um.

## Consequências

- ➕ Nenhum resultado se perde por aproximação, e o filtro por agente é exato.
- ➕ A pontuação pode ser explicada, o que ajuda a depurar.
- ➖ O tempo cresce com o número de trechos do agente. Perto de 100 mil, será preciso um índice (HNSW).
- ➖ O peso 0,1 vale para este modelo. Outro modelo exige nova medição.
- ➖ A API também carrega o modelo, para as perguntas: mais 1,1 GB de memória, além do worker.
- ➖ O dicionário é português. Textos em outras línguas dependem mais dos vetores.
- **Cuidado com os números:** as perguntas foram escritas por quem fez a busca, e o peso foi escolhido com elas. A Etapa
  07 mede com perguntas novas. O comparador das fórmulas ainda não está no
  repositório: ele entra nessa etapa.
