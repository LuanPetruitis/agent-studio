# Fase 2 · Etapa 03 — Divisão em trechos (*chunking*)

## 1. Objetivo

Cortar cada documento em trechos pequenos, sem quebrar ideias, e guardá-los no banco.

**O que você vai aprender:** como o tamanho, a sobreposição e o lugar do corte afetam um RAG, e como escrever o
algoritmo sem biblioteca.

---

## 2. Conceitos

### 2.1 Por que cortar

- **Busca:** cada trecho vira um vetor, um resumo numérico do significado. O vetor de um documento inteiro mistura
  assuntos e não se parece com nenhuma pergunta.
- **Limite do modelo:** alguns modelos de embeddings leem só 512 tokens e ignoram o resto, sem avisar.
- **Custo:** mandar 5 trechos ao modelo custa muito menos do que mandar 200 páginas.

### 2.2 Tamanho

| Trecho pequeno | Trecho grande |
|---|---|
| fala de um assunto só | mistura assuntos |
| a busca acerta com precisão | o vetor fica genérico |
| pode perder o contexto | traz a regra junto com a exceção |

Não existe número certo. Começamos com 1.600 caracteres, de 300 a 600 tokens.

> **Atualização (Etapa 07):** medimos quatro tamanhos e mudamos para 800, com até 100 de repetição
> ([ADR 012](../decisoes/012-trechos-de-800-caracteres.md)). O resto deste capítulo mostra os números da época.

O plano falava em 500 a 800 tokens. Reduzimos porque um dos modelos candidatos lê só 512.

### 2.3 Sobreposição

Repetir o fim de um trecho no começo do próximo ajuda quando o corte separa duas frases ligadas. O preço é
guardar e buscar texto repetido. Usamos até 200 caracteres.

### 2.4 Estratégias

| Estratégia | Como corta | Problema |
|---|---|---|
| Fixa | a cada N caracteres | quebra palavras e frases |
| **Recursiva** (a nossa) | no melhor lugar que couber | depende da pontuação |
| Por estrutura (também usamos) | nunca mistura dois títulos | gera trechos pequenos |
| Semântica | quando o assunto muda, segundo um modelo | mais lenta e cara |

---

## 3. Passo a passo

Tudo em `app/services/chunking.py`.

### 3.1 Dividir em peças (`find_pieces`)

```python
SEPARATORS = [
    re.compile(r"\n\s*\n"),          # parágrafos
    re.compile(r"(?<=[.!?…])\s+"),   # frases
    re.compile(r"\n"),               # linhas
    re.compile(r"\s+"),              # palavras
]
```

Se o texto cabe no limite, é uma peça. Se não cabe, a função corta com o primeiro separador e chama a si mesma,
com o próximo separador, para cada parte. Um parágrafo que cabe nunca é quebrado.

Frases vêm antes de linhas por causa do PDF: nele, cada linha da página termina em uma quebra, no meio da frase.

### 3.2 Juntar as vizinhas (`join_pieces`)

As peças são somadas enquanto cabem. Para a sobreposição, voltamos algumas peças **inteiras**. Se a última é
maior que 200 caracteres, nada se repete: o corte já caiu em um bom lugar.

```
peças:     [A] [B] [C] [D] [E]
trecho 1:  [A   B   C]
trecho 2:          [C   D   E]
```

Trabalhamos com posições (início, fim), não com cópias. Cada trecho é uma fatia **exata** do texto, e a citação
pode mostrar as palavras originais.

### 3.3 Títulos e páginas (`split_sections`)

- **Com títulos:** cada seção é cortada sozinha. "Animais" e "Horários" nunca dividem um trecho.
- **Com páginas:** as páginas são unidas antes do corte, porque uma frase continua na página seguinte. O trecho
  guarda a primeira e a última página, encontradas com busca binária (`bisect`).

### 3.4 A tabela (`app/models/chunk.py`)

O trecho guarda `agent_id`, embora o documento já tenha essa informação. Toda busca vai filtrar por ele. Para
que nunca fique errado, a chave estrangeira usa as duas colunas:

```python
ForeignKeyConstraint(["document_id", "agent_id"], ["documents.id", "documents.agent_id"], ondelete="CASCADE")
```

O banco recusa um trecho que aponte para o documento de outro agente. Excluir o documento apaga os trechos.

### 3.5 Ver os trechos

`GET /agents/{agent_id}/documents/{document_id}/chunks` mostra o que a busca vai encontrar.

---

## 4. Como testar

```bash
make check
```

Em <http://localhost:8000/docs>, envie um documento e abra a rota `/chunks`. Leia três trechos **sem olhar o
original**. Se você não entende o trecho, o modelo também não vai entender.

### O que medimos

Os 31 capítulos deste tutorial, com 211 mil caracteres, mesmo limite e mesma sobreposição:

| | Corte a cada N caracteres | Nosso |
|---|---|---|
| Trechos | 151 | 156 |
| Cortados no meio de uma palavra | 53% | 0% |
| Cortados fora do fim de uma frase ou linha | 91% | 0% |

Isso prova que o corte é mais limpo. **Não prova que a busca melhora.** Só a Etapa 07 pode dizer.

---

## 5. Erros comuns / armadilhas

- **Escolher o tamanho por tradição.** Meça com as suas perguntas.
- **Perder o contexto do título.** "Custa R$ 40" sozinho não diz o quê. Guardamos os títulos para somá-los ao
  trecho na Etapa 04.
- **Laço infinito na sobreposição.** Se voltar peças demais, o próximo trecho não avança. Um teste com 500 textos
  aleatórios confere que sempre há avanço e que nada se perde.
- **Contar caracteres e achar que são tokens.** É uma aproximação. Em português, 1 token tem perto de 4
  caracteres, mas isso varia por modelo.

**Limites conhecidos:** uma tabela grande é dividida, e só o primeiro trecho mantém o cabeçalho. Documentos com
muitos títulos geram trechos curtos: neste tutorial, 52 de 432 têm menos de 200 caracteres.

---

## 6. Perguntas de entrevista

**Como você escolhe o tamanho do trecho?**
Começo dentro do limite do modelo de embeddings, com um valor médio, e comparo opções com perguntas de resposta
conhecida.

**Para que serve a sobreposição?**
Para não separar frases que dependem uma da outra. Em excesso, enche a busca de repetições.

**O que é chunking recursivo?**
Tentar o melhor separador e só usar o próximo no que ainda não coube: parágrafo, frase, linha, palavra.

**Por que guardar metadados no trecho?**
Página e títulos permitem citar a fonte e dão contexto. O agente permite filtrar com segurança.

**Quando usar chunking semântico?**
Quando o texto não tem estrutura e a medição mostra ganho que justifique o custo.

---

## 7. Para ir além

- Mude `MAX_CHARACTERS` para 400 e depois 4.000. Compare os trechos do mesmo documento.
- Leia o código do `RecursiveCharacterTextSplitter`, do LangChain, e compare com o nosso.
- Pesquise *parent document retrieval*: buscar com trechos pequenos e enviar o trecho maior ao modelo.
