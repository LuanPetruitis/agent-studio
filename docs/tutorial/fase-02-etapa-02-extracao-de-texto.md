# Fase 2 · Etapa 02 — Extração de texto

## 1. Objetivo

Transformar PDF, DOCX, TXT e MD em texto, guardando a página ou os títulos de cada parte.

**O que você vai aprender:** por que extrair texto é mais difícil do que parece e como abrir arquivos
desconhecidos sem colocar o sistema em risco.

---

## 2. Conceitos

### 2.1 Cada formato guarda uma coisa diferente

| Formato | O que existe dentro | O que conseguimos |
|---|---|---|
| PDF | letras em posições da página | texto e **página**, sem títulos |
| DOCX | parágrafos, estilos e tabelas | texto e **títulos**, sem página |
| MD | texto com marcas (`#`) | texto e **títulos** |
| TXT | só bytes | texto |

O DOCX não tem página porque ela só existe quando o Word desenha o documento. Muda com a fonte e o papel.

### 2.2 Por que PDF é difícil

Um PDF não diz "este é um parágrafo". Ele diz "desenhe esta letra na posição 50, 700". A biblioteca reconstrói
linhas e espaços por aproximação. Colunas, tabelas e cabeçalhos repetidos podem sair misturados.

Um documento escaneado é ainda mais simples: só uma foto. Não há letras para extrair. É o caso do OCR, na
Etapa 10.

### 2.3 Guardar a origem agora

A citação da Etapa 08 vai dizer "página 3" ou "Regras › Animais". Essa informação só existe na extração. Se
juntarmos tudo em um texto único, ela se perde para sempre.

### 2.4 Arquivos que atacam

- **Bomba de compressão:** um arquivo de 200 KB que vira centenas de megabytes ao abrir.
- **Arquivo que nunca termina:** a biblioteca fica presa em um cálculo.
- **Falha grave:** a biblioteca derruba o programa inteiro.

Uma *thread* não resolve. O Python não consegue interromper uma, e todas dividem a mesma memória. Um **processo**
separado pode ser encerrado à força e tem a própria memória.

---

## 3. Passo a passo

### 3.1 O resultado (`app/services/extraction.py`)

```python
@dataclass(frozen=True)
class Section:
    text: str
    page: int | None = None
    headings: list[str] = field(default_factory=list)
```

Todo formato vira uma lista de `Section`. As próximas etapas não precisam saber de onde o texto veio. É a mesma
ideia dos adaptadores de provedores.

### 3.2 Títulos (`split_by_headings`)

A função recebe linhas com um nível: 0 é texto comum, 1 a 9 são títulos. Um título novo encerra os do mesmo nível
ou mais profundos:

```
# Regras        → ["Regras"]
## Animais      → ["Regras", "Animais"]
# Horários      → ["Horários"]
```

Um título sem nada abaixo, como "Telefone: 9999", vira texto. Senão a informação sumiria.

### 3.3 PDF

- Lemos página por página. Páginas vazias são **contadas** em `pages_without_text`, para avisar o usuário.
- Muitos PDFs só proíbem copiar ou imprimir e abrem com senha vazia. Tentamos essa senha antes de recusar.

### 3.4 DOCX

- Os títulos vêm do **estilo**. O Word em português mostra "Título 1", mas no arquivo o nome é em inglês.
- Quem só aumenta a letra não cria um título. O sistema vê um parágrafo comum.
- Cada linha de tabela vira uma linha de texto: `Taxa pet | R$ 40`. O valor continua ao lado do nome.
- Uma linha em branco separa os parágrafos. A Etapa 03 vai cortar ali.

### 3.5 Texto puro

Tentamos UTF-8 e, se falhar, `cp1252`, usado em arquivos antigos do Windows. A ordem importa: quase qualquer
arquivo "abre" como `cp1252`, mas "ação" sairia como "aÃ§Ã£o".

### 3.6 O processo separado (`app/services/reading.py`)

```python
async with _turn:
    with anyio.fail_after(TIME_LIMIT_SECONDS):
        return await to_process.run_sync(_extract_with_limits, kind, content, cancellable=True)
```

- `_turn` deixa ler dois arquivos por vez. O relógio só começa quando chega a vez.
- `fail_after` desiste em 30 segundos.
- `cancellable=True` encerra o processo. Sem isso, desistir não liberaria nada.
- `RLIMIT_AS` limita a memória a 1 GB. Funciona no Linux, onde os contêineres rodam. No macOS, não.

### 3.7 Banco e API

A migration 0011 cria `sections` e `pages_without_text`. O texto fica em JSONB e, como o arquivo, só é carregado
quando pedido.

`GET /agents/{agent_id}/documents/{document_id}/text` mostra o que foi lido. É a ferramenta para responder "por
que o agente não sabe isso?": se não aparece ali, ele não tem como saber.

| Situação | `code` |
|---|---|
| Sem texto, provavelmente escaneado | `no_text` |
| Precisa de senha | `protected_file` |
| Danificado | `unreadable_file` |
| Texto, páginas, tempo ou memória demais | `too_complex` |

Por enquanto a leitura acontece durante o envio. Na Etapa 05 ela vai para segundo plano.

---

## 4. Como testar

```bash
make check
```

Para usar de verdade, entre em <http://localhost:3000>, abra <http://localhost:8000/docs> no mesmo navegador,
envie um arquivo e use o `id` da resposta na rota `/text`. Compare com o original:

- os acentos estão certos?
- as tabelas ainda fazem sentido?
- o cabeçalho de cada página aparece repetido?

---

## 5. Erros comuns / armadilhas

- **Não olhar o texto extraído.** Muitos problemas de RAG nascem aqui e são atribuídos ao modelo.
- **Aceitar PDF sem texto em silêncio.** O agente diria "não encontrei", e ninguém saberia o motivo.
- **Mostrar o erro da biblioteca.** A mensagem pode trazer parte do documento. Guardamos só o tipo do erro.
- **Gravar o texto sem limpar.** O Postgres recusa o caractere nulo, e alguns PDFs têm.
- **Confiar só nos testes que passam.** Ao injetar 23 defeitos, três não foram detectados. Um era código
  repetido, que foi removido. Os outros dois ganharam testes.

**Limites conhecidos:** cabeçalhos e rodapés de PDF se repetem, colunas podem se misturar, e caixas de texto,
notas e cabeçalhos do Word não são lidos.

---

## 6. Perguntas de entrevista

**Por que a extração é importante no RAG?**
O modelo só vê o que foi extraído. Um erro aqui não se corrige com um prompt melhor.

**Como você trata um PDF escaneado?**
Detecto que não há texto e aviso. Para ler, uso OCR, que é mais lento e pode errar letras.

**Por que um processo, e não uma thread?**
Um processo pode ser encerrado e tem limite de memória próprio. Uma falha nele não derruba a API.

**Que metadados você guarda?**
Página e caminho de títulos. Eles permitem citar a fonte e dão contexto a um trecho isolado.

**O que é uma bomba de compressão?**
Um arquivo pequeno que cresce muito ao abrir. Confiro o tamanho declarado antes e limito a memória durante.

---

## 7. Para ir além

- Envie o mesmo documento em PDF e em DOCX e compare os textos.
- Compare `pypdf` com `pdfplumber` em uma página com tabela.
- Pesquise extração com modelos de visão, que leem a página como imagem. O que ela resolve e quanto custa?
