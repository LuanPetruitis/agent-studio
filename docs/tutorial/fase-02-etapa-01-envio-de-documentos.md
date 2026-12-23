# Fase 2 · Etapa 01 — Envio de documentos

## 1. Objetivo

Receber os arquivos que o agente vai consultar: PDF, DOCX, TXT e MD. Dá para enviar, listar e excluir pela API.

**O que você vai aprender:** a tratar um arquivo como a entrada menos confiável do sistema.

Ainda não lemos o texto. Isso começa na Etapa 02, e a tela chega na Etapa 09.

---

## 2. Conceitos

### 2.1 O caminho do RAG

```
arquivo ─► texto ─► trechos ─► vetores ─► busca ─► resposta com citação
 (01)      (02)      (03)      (04, 05)   (06, 07)       (08)
```

Um erro no começo contamina o resto. Se um arquivo entra repetido, por exemplo, os mesmos trechos ocupam
dois lugares na busca e expulsam outros úteis.

### 2.2 Tudo que chega pode ser mentira

| O que o navegador envia | Como pode enganar | O que fazemos |
|---|---|---|
| Nome | `../../etc/passwd`, ou caracteres invisíveis | só para exibir, nunca como caminho |
| Tipo (`Content-Type`) | quem envia escreve o que quiser | ignorar |
| Extensão | um programa renomeado para `.pdf` | conferir com o conteúdo |
| Tamanho (`Content-Length`) | pode faltar | contar o que realmente chega |

### 2.3 Assinatura de arquivo

Muitos formatos começam com bytes fixos. Um PDF tem `%PDF-` no início. Um DOCX é um ZIP com um arquivo
`word/document.xml` dentro. Uma planilha XLSX também é um ZIP, então conferir só "é um ZIP" não basta.

Texto puro não tem assinatura. Usamos uma pista: arquivos binários quase sempre têm o byte zero, e textos não.

A assinatura **não prova que o arquivo é seguro**. Ela só recusa cedo o que com certeza está errado.

### 2.4 Hash de conteúdo

SHA-256 transforma qualquer conteúdo em 32 bytes. Conteúdos iguais dão o mesmo resultado, com qualquer nome.
Assim achamos repetidos sem comparar arquivos inteiros.

Na Fase 1.5 usamos Argon2 para senhas, que é lento de propósito. Aqui queremos o contrário: rapidez.

### 2.5 Onde guardar

No próprio Postgres. A comparação com pasta e S3 está na [ADR 008](../decisoes/008-arquivos-no-postgres.md).

---

## 3. Passo a passo

### 3.1 O limite vem antes de tudo (`app/core/body_limit.py`)

O FastAPI lê o corpo inteiro da requisição **antes** de conferir quem enviou. Sem limite, uma pessoa sem conta
poderia encher o disco do servidor. Por isso o limite fica em um *middleware*, que roda antes das rotas:

```python
received += len(message.get("body", b""))
if received > limit:
    raise error
```

O corpo chega em pedaços. Somamos cada um e paramos assim que passa do limite. No teste com um arquivo de
60 MB, o envio foi interrompido perto de 13 MB.

São dois limites: 1 MB para o JSON das outras rotas e 10 MB para arquivos, com uma folga para o "envelope" do
formulário. A recusa herda de `HTTPException` porque o FastAPI transforma qualquer outro erro do corpo em 400.

### 3.2 O nome (`clean_name`, em `app/services/files.py`)

- `rsplit("/")` remove as pastas, também no formato do Windows.
- `normalize("NFC")` junta letra e acento. O Mac pode enviar "ã" como dois caracteres.
- A categoria `C` do Unicode remove quebras de linha e as marcas que invertem a escrita. Com elas, um arquivo
  `.txt` poderia aparecer na tela como `.pdf`.

### 3.3 O conteúdo (`check_content`)

Um `match` por tipo aplica a seção 2.3. No DOCX, lemos só a **lista de nomes** do ZIP, sem descompactar. Um ZIP
pequeno pode virar gigabytes ao ser aberto (*zip bomb*). Esse cuidado volta na Etapa 02, quando formos abrir.

### 3.4 As regras (`app/services/documents.py`)

A ordem importa:

1. Confere se o agente é da conta, e **devolve a conexão** do banco.
2. Examina o arquivo em uma *thread*, para não atrasar as outras requisições.
3. Trava o agente (`FOR UPDATE`) e só então confere repetição e quantidade.

Sem a trava, cinco envios simultâneos veriam "49 documentos" e todos passariam do limite de 50.

O passo 1 aplica a lição da [revisão da Fase 1.5](fase-01.5-etapa-09-revisao.md): não segurar conexão durante
um trabalho demorado.

### 3.5 A tabela (`app/models/document.py`)

```python
content: Mapped[bytes] = mapped_column(LargeBinary, deferred=True, deferred_raiseload=True)
```

`deferred` deixa o conteúdo fora das consultas. `deferred_raiseload` gera um erro se alguém tentar ler sem
pedir. Sem isso, listar 50 documentos poderia trazer 500 MB.

O documento pertence ao **agente**, não a uma versão dele. Trocar o prompt não exige enviar tudo de novo. Em
troca, uma conversa antiga passa a consultar os documentos atuais.

### 3.6 As respostas da API

| Situação | Status | `code` |
|---|---|---|
| Arquivo grande | 413 | `file_too_large` |
| Extensão não aceita | 415 | `unsupported_file` |
| Conteúdo não combina com a extensão | 422 | `wrong_content` |
| Vazio | 422 | `empty_file` |
| Repetido | 409 | `duplicate_document`, com o nome do que já existe |
| Mais de 50 | 409 | `too_many_documents` |

---

## 4. Como testar

```bash
make check
```

Para usar de verdade, entre em <http://localhost:3000>, abra <http://localhost:8000/docs> no mesmo navegador e
use `POST /agents/{agent_id}/documents`. O `agent_id` aparece no endereço da página do agente.

Experimente também renomear uma imagem para `.pdf` e enviar o mesmo arquivo duas vezes.

---

## 5. Erros comuns / armadilhas

- **Conferir o tamanho só dentro da rota.** Quando ela começa, o arquivo já chegou inteiro.
- **Confiar no `Content-Length`.** No envio em pedaços ele não existe.
- **Usar o nome recebido como caminho.** É a falha *path traversal*.
- **Achar que assinatura é antivírus.** Um PDF válido ainda pode ser malicioso.
- **Testar só com arquivos inventados.** Usar a API de verdade mostrou que a recusa por tamanho vinha sem `code`,
  e a tela não teria como explicar o erro. Os testes conferiam só o status.

**O que ainda falta:** os envios não têm limite de frequência por conta, e um agente cheio ocupa até 500 MB.
Cuidar disso antes de abrir ao público.

---

## 6. Perguntas de entrevista

**Como você valida um upload?**
Limite de tamanho enquanto chega, lista de extensões aceitas, conferência do conteúdo e nome usado só para
exibir. Quem abre o arquivo depois ainda precisa de limites próprios.

**Por que não confiar no `Content-Type`?**
Ele é escrito por quem envia. Serve como dica, não como prova.

**Como evita documentos repetidos no RAG?**
Com o hash do conteúdo e uma restrição única por agente. Repetidos ocupariam lugares na busca. Isso não pega
versões quase iguais do mesmo texto.

**Quando guardar arquivos no banco?**
Quando são pequenos e poucos, e a consistência com os dados vale mais. Com volume, um armazenamento de objetos.

**Como impede que envios simultâneos passem do limite?**
Com uma trava na linha do agente antes de contar. Contar e inserir sem trava deixa uma janela entre os dois.

---

## 7. Para ir além

- Abra um `.docx` com `unzip -l arquivo.docx` e veja o que há dentro.
- Leia o guia *File Upload Cheat Sheet*, da OWASP.
- Pesquise *zip bomb* e pense em como a Etapa 02 deve se proteger.
- Troque uma letra de um arquivo e compare com `shasum -a 256`.
