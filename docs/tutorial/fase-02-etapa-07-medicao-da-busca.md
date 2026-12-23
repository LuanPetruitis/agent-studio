# Fase 2 · Etapa 07 — Medição da busca

## 1. Objetivo

Saber, com números confiáveis, quanto a busca acerta, e usar isso para decidir o tamanho dos trechos.

**O que você vai aprender:** como montar um conjunto de avaliação, que métricas usar em RAG e como não se enganar com
os próprios números.

---

## 2. Conceitos

### 2.1 Corrigir a própria prova

Na Etapa 06, escolhemos a fórmula com as mesmas perguntas que a mediram. É como estudar com o gabarito. A nota de verdade só aparece
com perguntas **novas**, que não participaram da escolha.

### 2.2 As métricas

| Métrica | Pergunta que responde |
|---|---|
| Certo em 1º | O melhor trecho é o certo? |
| *Recall@5* | O certo está entre os 5 primeiros? |
| MRR | Em que posição média aparece? 1º vale 1; 2º, 0,5; 3º, 0,33 |
| **Dentro do orçamento** | O certo cabe no texto que o modelo vai ler? |

A última é a que mais importa em RAG. O modelo lê todos os trechos enviados, então ser o 1º ou o 4º muda pouco. **Ficar de
fora** muda tudo.

### 2.3 Margem de erro

Com 48 perguntas, "73%" significa "algo entre 59% e 83%". É o **intervalo de confiança**. Diferenças de 2 ou 3 pontos são acaso.

Para comparar duas versões, há um jeito melhor: usar as mesmas perguntas e contar quais **mudaram**.

### 2.4 Só a busca

Aqui medimos se o trecho certo foi encontrado. Se a **resposta** é boa é outra medição, na Fase 4. Separar as duas mostra onde
está o defeito.

---

## 3. Passo a passo

### 3.1 Documentos que não foram feitos para o teste

Usamos 41 documentos deste repositório: o plano, 8 ADRs e 32 capítulos. A versão é fixa (`469d2e8`), porque os documentos
mudam e o gabarito não pode mudar junto.

### 3.2 As perguntas (`evals/search_questions_pt.json`)

| Tipo | Quantas | Exemplo |
|---|---|---|
| significado | 20 | "Publiquei uma credencial por engano. Qual o primeiro passo?" |
| termo | 16 | "Para que serve o pool_pre_ping?" |
| informal | 12 | "qto custa rodar os teste com a ia de vdd" |
| sem resposta | 12 | "Como conecto o agente ao Slack da empresa?" |

O gabarito não é "o trecho 37", e sim uma **frase** que o trecho precisa conter. Assim ele vale para qualquer tamanho.

### 3.3 O gabarito também erra

A primeira medição deu 48% entre os 5 primeiros. Lendo os erros, vimos este:

> "Quanto tempo fico conectado?" → 1º resultado: "A sessão dura 30 dias". **Contado como erro.**

O mesmo fato estava em dois documentos, e só anotamos um. Procuramos cada fato nos documentos inteiros e acrescentamos 36
frases. O resultado foi a 65%, **sem mudar a busca**.

Procurar só nos resultados da busca seria mais rápido, e errado: favoreceria o método que já estava em uso.

### 3.4 O medidor (`evals/measure_search.py`)

Usa a busca do sistema, não uma cópia, em um banco temporário. Os vetores ficam guardados em disco: a primeira medição leva cerca de 1
minuto, e as seguintes, poucos segundos.

### 3.5 Resultado 1: a fórmula se confirmou

Com perguntas novas e trechos de 800:

| | Certo em 1º | Entre os 5 | Dentro de 8.000 caracteres |
|---|---|---|---|
| Só vetores | 46% | 67% | 81% |
| Só palavras | 44% | 60% | 75% |
| RRF | 46% | 58% | 85% |
| **A nossa** | **56%** | **73%** | **88%** |

Repare nos números **menores** que os da Etapa 06. Aqueles vinham de perguntas fáceis, com um fato por texto.

### 3.6 Resultado 2: trechos menores

De 1.600 para 800 caracteres, 4 perguntas melhoraram em 1º lugar e nenhuma piorou. O motivo: um trecho grande com cinco perguntas de entrevista
tem um vetor que é a média de cinco assuntos, e não representa bem nenhum. Ver a
[ADR 012](../decisoes/012-trechos-de-800-caracteres.md).

### 3.7 Resultado 3: a semelhança não sabe dizer "não sei"

| | Melhor semelhança |
|---|---|
| Perguntas com resposta | de 0,41 a 0,69 |
| Perguntas sem resposta | de 0,30 a 0,58 |

As faixas se misturam. Bolo de cenoura fica longe, mas "conectar ao Slack" parece muito com o assunto do projeto. Quem vai
decidir é o modelo, lendo os trechos.

---

## 4. Como testar

```bash
make measure-search
```

Para comparar tamanhos, com o primeiro servindo de base:

```bash
cd backend && uv run python -m evals.measure_search --sizes 1600:200 800:100
```

O medidor também tem testes: injetamos 8 defeitos nele, e todos foram pegos. Uma régua torta é pior que nenhuma.

---

## 5. Erros comuns / armadilhas

- **Ajustar e medir com as mesmas perguntas.** A nota sobe e a qualidade não.
- **Confiar no gabarito sem ler os erros.** Um terço dos nossos não era erro da busca.
- **Comparar tamanhos com o mesmo número de trechos.** Os maiores levam mais texto e parecem melhores.
- **Comemorar 2 pontos.** Com 48 perguntas, uma só já vale 2 pontos.
- **Ajustar a busca até acertar a última pergunta.** O conjunto vira treino, e é preciso escrever outro.

**Limites conhecidos:** as perguntas foram escritas por quem conhece os documentos, que são todos técnicos. Os erros que
sobraram são gírias, como "esqueci a senha", e respostas escondidas em listas longas.

---

## 6. Perguntas de entrevista

**Como você avalia um RAG?**
Em duas partes. Na busca, se o trecho certo chega ao modelo. Na resposta, se ela é fiel ao trecho. Separadas, mostram onde
está o defeito.

**O que é recall@k?**
A fração das perguntas em que o trecho certo está entre os k primeiros.

**Como escolheu o tamanho dos trechos?**
Medi quatro tamanhos com as mesmas perguntas e a mesma quantidade de texto. 800 caracteres melhorou 4 e não piorou nenhuma.

**48 perguntas bastam?**
Para achar problemas grandes, sim. Para diferenças pequenas, não. Por isso mostro o intervalo de confiança.

**Por que não usar um limite de semelhança para dizer "não sei"?**
Porque as faixas se misturam. O limite que barra as perguntas sem resposta também barra perguntas boas.

---

## 7. Para ir além

- Escreva 10 perguntas sem olhar os documentos e compare o acerto. Você não conhece as palavras exatas: esse é o caso real.
- Pesquise *reranking*: um modelo que relê os 20 primeiros e os reordena.
- Pesquise reescrita da pergunta: um modelo barato transforma "esqueci a senha" em "recuperação de senha".
