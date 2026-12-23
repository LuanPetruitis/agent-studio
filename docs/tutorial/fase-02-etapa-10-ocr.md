# Fase 2 · Etapa 10 — OCR: ler PDFs escaneados e fotos

## 1. Objetivo

Fazer o agente consultar documentos que são **imagens**: PDF escaneado, JPG e PNG.

**O que você vai aprender:** o que é OCR, como escolher uma ferramenta medindo, por que ler as letras é só metade do trabalho
e como limitar uma tarefa pesada.

---

## 2. Conceitos

### 2.1 O que é OCR

*Optical Character Recognition*: transformar a **imagem** de um texto em texto. Você vê "R$ 40,00" na foto. O computador vê
pontos claros e escuros. O OCR faz a ponte, em dois passos:

1. **Detecção:** onde há linhas de texto?
2. **Reconhecimento:** o que está escrito em cada uma?

Depois disso, nada muda: trechos, embeddings, busca e citações funcionam como antes.

### 2.2 Uma leitura errada é pior que nenhuma

Sem OCR, o agente diz "não encontrei". Com uma leitura ruim, ele diz "a taxa é R$ 10" e ainda mostra a fonte. Por isso medimos
**números certos** separados das letras, e a tela avisa quando o texto veio de uma imagem.

### 2.3 Escolher medindo

| Foto torta e com sombra | Letras erradas | Números certos |
|---|---|---|
| Tesseract | 20,1% | 82% |
| **RapidOCR** | **0,3%** | **100%** |

Em páginas limpas, os dois empatam. A diferença só aparece no caso difícil, então é ele que precisa estar no teste. A
comparação completa está na [ADR 014](../decisoes/014-ocr-local-com-rapidocr.md).

> **Atenção:** nós criamos essas páginas. Elas servem para comparar ferramentas, não para prometer 0,3% em um documento real.

### 2.4 Ler não é entender a página

O OCR devolve linhas soltas, cada uma com sua posição. Faltam três respostas:

- **Que lado é para cima?** Fotos chegam deitadas ou de cabeça para baixo.
- **Há colunas?** Lidas de cima para baixo, duas colunas viram uma frase sem sentido.
- **É uma tabela?** Aí é o contrário: a linha inteira precisa ficar junta, com o preço ao lado do produto.

---

## 3. Passo a passo

### 3.1 Quais páginas precisam de OCR (`extraction.py`)

```python
if not text.strip() or (len(text) < STAMP_CHARACTERS and is_photo(number)):  # resumido
    to_see.append(number)
```

- **Página sem texto:** vai para o OCR.
- **Pouco texto sobre uma foto:** também vai. Aplicativos de escanear deixam um carimbo, como "Digitalizado com…", e a página
  pareceria ter texto.
- **O resto não vai.** Texto digital é exato. Trocar por uma leitura só pioraria.

### 3.2 Ler a imagem (`ocr.py`)

1. **Abrir com cuidado.** Um PNG de 17 KB pode declarar 144 milhões de pontos. Conferimos o tamanho **antes** de abrir.
2. **Seguir a nota da câmera.** O celular salva a foto deitada, com uma anotação (EXIF) que diz como girar.
3. **Reduzir** para 3 milhões de pontos. Define o tempo e a memória. Tiras muito finas ganham uma borda branca
   ([Etapa 11](fase-02-etapa-11-revisao.md)).
4. **Achar as linhas** e olhar as cinco mais longas para saber a direção.
5. **Girar a página** e ler.

O passo 4 nasceu de um erro. O motor sabe decidir a direção de cada linha, mas um "6,90" sozinho virava "06'9": ele achava
que o preço estava de cabeça para baixo. Agora a **página inteira** decide, por votação.

### 3.3 Montar a ordem (`layout.py`)

- Procura um espaço vertical que separe o texto em dois lados.
- Só considera **colunas** se os dois lados tiverem frases (linhas longas). Uma coluna de preços é curta, então é tabela.
- Um título que atravessa a página separa o que vem antes do que vem depois.
- Em tabelas, junta a linha com ` | `: `Válvula de retenção | VR-1108 | 4 | R$ 218,60`.

### 3.4 Limites (`reading.py`)

| Limite | Valor | Se passar |
|---|---|---|
| Tempo por página | 60 s | a página conta como não lida |
| Páginas por arquivo | 200 | as outras contam como não lidas |
| Tempo por arquivo | 15 min | idem |
| Memória | 3 GB | a página conta como não lida, ou o documento é tentado de novo |

Uma página ruim não derruba as outras. Se **nenhuma** puder ser lida, o documento falha com um aviso.

**O limite de memória mudou de tipo.** Antes, `RLIMIT_AS` contava endereços **reservados**: 3,5 GB para o OCR, que usa menos
de 1 GB. `RLIMIT_DATA` conta só a área de dados, que chegou a 2,2 GB no pico.

### 3.5 Banco e tela

- A migration `0017` aceita `jpg` e `png` e cria `pages_from_images`.
- A tela avisa: *"Texto lido da imagem de 3 páginas. Pode haver letras ou números trocados: confira em 'Ver texto'."*

---

## 4. Como testar

```bash
make up
```

Na aba **Documentos** de um agente, envie a foto de um documento impresso. Clique em **Ver texto** e compare com o papel,
principalmente valores, datas e nomes.

```bash
cd backend && uv run pytest tests/unit/test_ocr.py tests/unit/test_layout.py tests/unit/test_reading.py
```

Se você enviou um PDF escaneado antes desta etapa, apague-o e envie de novo.

---

## 5. Erros comuns e armadilhas

- **Testar só com páginas limpas.** Qualquer ferramenta vai bem nelas.
- **Confiar em testes no Mac.** O limite de memória só existe no Linux. Com 2 GB, tudo passava no Mac, e a segunda imagem
  falhava no contêiner.
- **Medir só letras.** 1% de erro parece ótimo, até cair no preço.
- **Usar OCR em tudo.** É mais lento e menos exato que o texto digital.
- **Fonte de teste sem acentos.** Ela desenhava quadradinhos no lugar de "á", e a culpa parecia ser do OCR.
- **Pedaços repetidos.** Em linhas apertadas, uma letra ou número pode sair duas vezes.
- **Fotos HEIC do iPhone** não são aceitas. Exporte como JPG.

---

## 6. Perguntas de entrevista

**1. Quando usar OCR em um sistema de RAG?**
Só em páginas sem texto digital. Ele é mais lento e pode errar, e o erro segue até a resposta.

**2. Como você escolheria uma ferramenta de OCR?**
Com páginas parecidas com as reais e texto conhecido, medindo letras, números, tempo e memória. Os casos difíceis é que
separam as opções.

**3. Por que não enviar a imagem direto para um modelo com visão?**
É uma opção boa para páginas complexas. Mas custa por página, envia o documento para fora e pode completar com algo plausível
que não está escrito. Aqui queríamos ler sem custo e sem chave.

**4. Por que a ordem de leitura importa para a busca?**
O embedding representa o trecho. Se ele mistura duas colunas, ou separa o preço do produto, a busca pode achar o trecho e a
resposta sair errada.

**5. Como se proteger de uma imagem maliciosa?**
Conferir a assinatura e as dimensões antes de abrir, ler em outro processo e limitar tempo e memória.

---

## 7. Para ir além

- Fotografe o mesmo papel com luz boa, com sombra e torto. Onde aparecem os primeiros erros?
- Avise também **na citação** que o texto veio de uma imagem.
- Leia sobre *layout analysis*: modelos que reconhecem títulos, tabelas e colunas.
- Compare com um modelo com visão em uma tabela sem linhas.
