# Fase 2 · Etapa 04 — Embeddings

## 1. Objetivo

Transformar cada trecho em um vetor que representa o significado e guardá-lo no `pgvector`.

**O que você vai aprender:** o que é um embedding, como escolher um modelo com números e que cuidados tomar ao
rodar um modelo de outra pessoa.

---

## 2. Conceitos

### 2.1 O que é um embedding

Uma lista de números que funciona como um endereço no "mapa dos significados". Textos de sentido parecido ficam
perto, mesmo sem palavras em comum:

```
"Posso levar meu cachorro?"                    ●
"Animais de pequeno porte são bem-vindos"       ●        ← perto
"A senha da rede expira a cada 90 dias"                             ●   ← longe
```

O mapa do nosso modelo tem 1.024 dimensões, não duas.

### 2.2 Não é o modelo que conversa

| | Embeddings (BGE-M3) | Conversa (Claude, ChatGPT, Gemini) |
|---|---|---|
| Recebe | texto | texto |
| Devolve | números | texto |
| Papel no RAG | **achar** os trechos | **escrever** a resposta |
| Onde roda | no nosso backend | no provedor, com a chave do usuário |

### 2.3 Medir a semelhança

O **cosseno** compara a direção de dois vetores: perto de 1 é parecido, perto de 0 não tem relação. Se todos têm o
mesmo comprimento (*normalizados*), o cosseno vira uma multiplicação simples.

O valor sozinho engana. No e5, textos sem relação alguma tinham semelhança de 0,77. O que importa é a **ordem**.

### 2.4 Quantização

Guardar cada número do modelo com 8 bits, em vez de 32. O arquivo cai para um quarto, com pequena perda.

---

## 3. Passo a passo

### 3.1 Comparar antes de escolher (`evals/`)

`search_pt.json` tem 48 textos parecidos com os de clientes reais e uma pergunta para cada um. As perguntas evitam
as palavras da resposta, porque esse é o caso difícil.

| | e5-small | BGE-M3 | BGE-M3 compactado |
|---|---|---|---|
| Certo em 1º lugar | 25% | 73% | 69% |
| Certo entre os 5 primeiros | 60% | 94% | 92% |
| Tamanho | 0,5 GB | 2,3 GB | 0,6 GB |

O e5 foi tão mal que a primeira suspeita foi um erro nosso. Testamos com o exemplo publicado pelos autores, e o
uso estava certo. **Desconfie de resultados surpreendentes, bons ou ruins.**

A decisão completa está na [ADR 009](../decisoes/009-embeddings-locais-com-bge-m3.md).

### 3.2 Baixar com segurança (`scripts/download_model.py`)

O endereço aponta para uma versão exata, e o SHA-256 confere cada arquivo. Se o arquivo mudar, a instalação para.
O formato ONNX guarda números e operações. O formato antigo do Python (*pickle*) pode executar código ao abrir.

### 3.3 Gerar o vetor (`app/services/embeddings.py`)

```python
encoding = tokenizer.encode(text)                       # texto → tokens
[tokens] = model.run(["last_hidden_state"], {...})      # tokens → um vetor para cada
vector = tokens[0, 0]                                   # o primeiro resume o texto
vector / np.linalg.norm(vector)                         # mesmo comprimento para todos
```

- O modelo só é carregado no primeiro uso. Sem documentos, a memória não é gasta.
- `CapacityLimiter(1)` processa um texto por vez. Lotes não ficaram mais rápidos e mudavam um pouco os números.
- Entre um trecho e outro, uma pergunta pode passar na frente de um documento grande.

### 3.4 Os títulos entram no texto

```
Taxas > Animais
Custa R$ 40
```

Sozinho, "Custa R$ 40" não diz o quê. Com os títulos, o vetor sabe.

### 3.5 No banco

`embedding VECTOR(1024)` fica na tabela `chunks`. O operador `<=>` calcula a distância do cosseno. Não há
índice vetorial, e a [Etapa 06](fase-02-etapa-06-busca-hibrida.md) mostra por quê.

### 3.6 A biblioteca que ligava para casa (`app/core/onnx.py`)

O `onnxruntime` envia dados de uso à Microsoft **por padrão**. Descobrimos por um aviso no log do contêiner.

Para provar a correção, rodamos o modelo em um contêiner sem internet, com o endereço da Microsoft apontando para
um servidor falso:

| `ORT_DISABLE_TELEMETRY` | Tentativas de conexão em 25 s |
|---|---|
| não definida | 3 |
| `1` | 0 |

A variável precisa existir **antes** do `import`. Por isso só um arquivo importa a biblioteca, e um teste garante
que continue assim.

---

## 4. Como testar

```bash
make model
```

```bash
make check
```

Para repetir a comparação, os modelos precisam estar em uma pasta, um por subpasta:

```bash
cd backend && uv run python -m evals.compare_embeddings .models bge-m3
```

Enviamos o `PLANO.md` e perguntamos "Quem paga pelo uso da IA?". O primeiro trecho encontrado foi "Usuários e
configurações do sistema", que explica as chaves de cada um. Já "O agente vai funcionar no zap?" achou trechos
menos exatos: gírias são difíceis.

---

## 5. Erros comuns / armadilhas

- **Misturar vetores de modelos diferentes.** O banco aceita se o tamanho for igual, e a busca vira sorteio.
- **Ignorar o limite de tokens.** O texto além do limite some sem aviso. Um teste confere que o final conta.
- **Escolher pelo ranking geral.** Em português, com as suas perguntas, a ordem pode mudar.
- **Achar que "local" significa "privado".** Confira o que as bibliotecas enviam.
- **Aceitar um teste que falha pelo motivo errado.** Ao injetar defeitos, tudo "falhava" em 0,3 s. Faltava um
  arquivo na cópia: o modelo nem era carregado.

**Limites conhecidos:** trechos grandes levam de 0,2 s a 0,5 s cada, e o envio espera todos. A Etapa 05 resolve.

---

## 6. Perguntas de entrevista

**O que é um embedding?**
Um vetor que representa o significado de um texto. Textos parecidos ficam próximos.

**Como você escolheu o modelo?**
Com perguntas em português de resposta conhecida. Comparei acerto, tamanho, tempo e licença.

**O que acontece se trocar o modelo?**
Preciso gerar todos os vetores de novo. Vetores de modelos diferentes não são comparáveis.

**Por que local, e não uma API?**
Privacidade, custo e independência do provedor de cada usuário. Em troca, uso memória e processador meus.

**Por que normalizar?**
Para comparar só a direção. O cosseno vira um produto interno, mais barato.

---

## 7. Para ir além

- Acrescente dez perguntas do seu dia a dia ao `search_pt.json` e veja se o acerto se mantém.
- Leia sobre *Matryoshka embeddings*, vetores que podem ser encurtados.
- Pesquise *reranking*, que reavalia os primeiros resultados com um modelo mais cuidadoso.
