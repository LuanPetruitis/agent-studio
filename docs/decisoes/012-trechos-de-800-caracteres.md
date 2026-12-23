# ADR 012 — Trechos de até 800 caracteres

- **Status:** aceita
- **Data:** 2026-12-23
- **Fase:** 2

## Contexto

O tamanho de 1.600 caracteres, da Etapa 03, era um palpite. Agora há como medir: 48 perguntas com resposta e 12 sem,
sobre 41 documentos deste projeto (`backend/evals/measure_search.py`).

## Opções consideradas

Tamanhos diferentes não podem ser comparados por "os 5 primeiros": cinco trechos grandes têm mais texto que cinco
pequenos. Por isso a última coluna usa a mesma quantidade de texto para todos: 8.000 caracteres.

| Tamanho | Trechos | Certo em 1º | Entre os 5 primeiros | Dentro de 8.000 caracteres |
|---|---|---|---|---|
| 400 | 871 | 52% | 75% | 90% |
| **800** | 572 | **56%** | 73% | **88%** |
| 1.600 (antes) | 516 | 48% | 65% | 81% |
| 3.000 | 513 | 48% | 65% | 81% |

Pergunta a pergunta, de 1.600 para 800: 4 melhoraram em 1º lugar, e nenhuma piorou.

## Decisão

- Trechos de até 800 caracteres, com até 100 de repetição.
- A busca devolve 10 trechos por padrão, em vez de 5: até 8.000 caracteres.
- Nenhum limite mínimo de semelhança (ver Consequências).

## Consequências

- ➕ Cada trecho trata de menos assuntos, e o vetor o representa melhor.
- ➖ Documentos de texto corrido geram perto do dobro de trechos.
- ➖ Documentos enviados antes continuam com o tamanho antigo até serem enviados de novo.
- **Não é uma prova definitiva.** Com 48 perguntas, a diferença pode ser acaso. Adotamos porque nada piorou.
- **Por que não 400:** o resultado é parecido, mas a medição só vê se a frase certa está no trecho. Ela não vê se o trecho
  basta para entender a resposta.
- **"Não sei" não sai da semelhança.** Um limite de 0,45 evitaria metade das buscas inúteis e perderia 8% das perguntas boas.
  Quem decide se os trechos respondem é o modelo, na Etapa 08.
