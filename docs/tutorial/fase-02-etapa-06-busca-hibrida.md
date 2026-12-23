# Fase 2 · Etapa 06 — Busca híbrida

## 1. Objetivo

Encontrar os trechos certos para uma pergunta, juntando significado e palavras.

**O que você vai aprender:** o que cada busca erra, como o Postgres trata palavras em português e por que a receita
pronta piorou o nosso resultado.

---

## 2. Conceitos

### 2.1 Duas buscas, dois defeitos

| Pergunta | Por significado | Por palavras |
|---|---|---|
| "Posso levar meu cachorro?" → "Animais são bem-vindos" | acha | não acha: nenhuma palavra em comum |
| "Erro E-4027" → há 300 códigos parecidos | confunde | acha |

Para um modelo, E-4027 e E-4072 significam quase a mesma coisa.

### 2.2 Palavras viram raízes

"Cancelamentos de diárias" e "cancelamento de diaria" precisam combinar. O Postgres aplica três passos:

1. Descarta palavras vazias: "de", "não", "você".
2. Tira os acentos.
3. Corta as terminações: "cancelamentos" vira `cancel`.

A ordem importa. Sem os acentos, "não" vira "nao", que não está na lista de palavras vazias.

### 2.3 Palavra rara vale mais (IDF)

"Quarto" aparece em metade dos trechos de uma pousada e quase nada diz. "Jacuzzi" aparece em um só e resolve a busca. O
peso é o logaritmo de quantos trechos existem para cada um que tem a palavra.

### 2.4 Juntar as listas

A receita dos tutoriais é o **RRF** (*Reciprocal Rank Fusion*): soma `1 / (60 + posição)` de cada lista. É simples e
dispensa escalas comparáveis. O defeito: só olha a **posição**, não a confiança.

---

## 3. Passo a passo

### 3.1 Medir antes de escrever

Criamos `evals/search_codes_pt.json`, com 24 textos quase iguais, e um catálogo com 300 códigos de erro. Acerto em 1º lugar:

| | Significado | Códigos e nomes | Catálogo |
|---|---|---|---|
| Só vetores | 69% | 88% | 87% |
| Só palavras | 2% | 92% | 100% |
| RRF | 21% | 92% | 95% |
| **A nossa fórmula** | **67%** | **92%** | **100%** |

O RRF derrubou o acerto por significado de 69% para 21%. Bastava um trecho errado repetir "quarto" para ganhar o 1º lugar na
lista de palavras.

### 3.2 A fórmula

```
pontuação = semelhança + 0,1 × parte da pergunta escrita no trecho
```

Se o trecho tem o código exato, a parte é grande e decide. Se tem só uma palavra comum, é pequena e quase não muda nada.
A troca é honesta: perdemos 2 pontos por significado e ganhamos 13 no catálogo.

### 3.3 A migration `0015`

```sql
translate(content, '-/', '  ')
```

Sem isso, o Postgres lê "E-4027" como a letra E e o número **negativo** −4027, e "check-in/check-out" como um caminho de
arquivo. A mesma função, `search_words`, corta a pergunta e o trecho. Se fossem duas, um dia seriam diferentes.

A coluna `words` é **gerada**: o banco a calcula sozinho, e ela nunca fica desatualizada.

### 3.4 A consulta (`app/services/search.py`)

Um `SELECT` em etapas (`WITH`):

1. `question`: as palavras da pergunta.
2. `found`: quais trechos do agente têm cada uma.
3. `weights`: o peso de cada palavra, contado **só nos documentos do agente**.
4. `matches`: a parte da pergunta que cada trecho tem, de 0 a 1.
5. `scored`: a semelhança dos vetores.

### 3.5 Por que não há índice vetorial

Um índice como o HNSW é **aproximado**: rápido, mas pode perder o trecho certo. E ele procura primeiro entre todos os
clientes, para depois filtrar o agente. Comparar com todos os trechos do agente levou 41 ms com 10 mil. Não há problema a resolver.

### 3.6 A rota

`POST /agents/{id}/documents/search` devolve os trechos com `similarity`, `words` e `score`. É `POST` porque a pergunta pode ser
longa e pessoal, e endereços ficam gravados em logs.

---

## 4. Como testar

```bash
make check
```

Em http://localhost:8000/docs, entre com a sua conta, envie um documento e use a rota `search`. Com o plano e cinco ADRs deste
projeto:

| Pergunta | 1º resultado | Pontuação |
|---|---|---|
| "VAULT_KEYS" | ADR do cofre, Consequências | 0,61 |
| "Por que SSE e não WebSocket?" | ADR de streaming, Decisão 1 | 0,77 |
| "Onde ficam guardados os arquivos enviados?" | ADR dos arquivos, Contexto | 0,67 |
| "O agente vai funcionar no zap?" | uma tabela sem relação direta | 0,53 |
| "Qual a receita de bolo de cenoura?" | ADR das sessões | 0,33 |

A última linha é importante: a busca **sempre** devolve algo. A Etapa 08 precisa ensinar o agente a dizer "não sei".

---

## 5. Erros comuns / armadilhas

- **Copiar a receita sem medir.** O RRF funciona para muita gente. Com os nossos textos, piorou.
- **Exigir todas as palavras.** É o padrão do Postgres (`plainto_tsquery`). Uma pergunta de verdade nunca combina inteira.
- **Contar palavras de todos os clientes.** O resultado de um mudaria com os documentos de outro.
- **Criar um índice por hábito.** Meça primeiro. O índice aproximado troca acerto por velocidade.
- **Testes que passam por sorte.** Com empate, a ordem é aleatória. O teste dos acentos passava uma vez a cada cinco
  mesmo com o código quebrado.

**Limites conhecidos:** gírias como "zap" ainda falham. "Wi-Fi" e "wifi" são palavras diferentes, e só o significado as aproxima.
A primeira pergunta depois de ligar o sistema leva cerca de 1 segundo a mais, enquanto o modelo carrega.

---

## 6. Perguntas de entrevista

**O que é busca híbrida?**
Juntar a busca por significado, com vetores, e a por palavras. Uma acha sinônimos; a outra, códigos e nomes.

**O que é RRF? Quando ele falha?**
Soma o inverso das posições nas listas. Falha quando uma das listas é fraca: ele ignora o quanto cada uma confia no resultado.

**O que é IDF?**
Um peso maior para palavras raras. O que aparece em todo lugar não ajuda a escolher.

**Quando usar um índice vetorial aproximado?**
Quando a busca exata ficar lenta. Com milhares de trechos por cliente, ela resolve e não perde resultados.

**Como você isolou os clientes na busca?**
Todo passo da consulta filtra pelo agente, inclusive a contagem das palavras. Um teste confere que documentos alheios não
mudam a pontuação.

---

## 7. Para ir além

- Mude `WORDS_WEIGHT` para 1 e rode `make check`: um teste vai mostrar o que se perde.
- Pesquise BM25, que também considera repetições e o tamanho do texto.
- Leia sobre HNSW e o parâmetro `ef_search`, que troca velocidade por acerto.
