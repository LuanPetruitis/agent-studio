# Fase 2 · Etapa 05 — Processamento em segundo plano

## 1. Objetivo

Responder ao envio na hora e preparar o documento depois, sem perder nada se o sistema cair.

**O que você vai aprender:** o que é uma fila, como fazer uma com o Postgres e por que o difícil não é o caminho
feliz, e sim o que acontece quando algo morre no meio.

---

## 2. Conceitos

### 2.1 Fila e worker

Pense em uma cozinha. O garçom (API) anota o pedido e volta ao salão. O cozinheiro (*worker*) pega um pedido por vez.
O cliente acompanha o status.

```
queued ──────► processing ──────► ready
  ▲                │
  └── worker ──────┼────────────► failed
      desligado
```

### 2.2 Dois workers, um pedido

Se os dois lerem "qual é o próximo?" ao mesmo tempo, pegam o mesmo. O Postgres resolve em uma linha:

- `FOR UPDATE` tranca a linha escolhida.
- `SKIP LOCKED` faz o outro pular a linha trancada, em vez de esperar.

### 2.3 E se o worker morrer?

Um worker morto não avisa. Por isso ele não recebe o documento, só uma **reserva com prazo** (*lease*) de 1 minuto.
Enquanto trabalha, renova. Se morrer, o prazo vence e o documento volta a ficar disponível.

### 2.4 E se ele não morreu, só estava lento?

Então dois workers têm o mesmo documento. O número da tentativa resolve (*fencing token*): cada reserva recebe um número
novo, e só salva quem tem o número atual.

### 2.5 Nem todo erro merece nova tentativa

| Erro | Exemplo | O que fazer |
|---|---|---|
| Do arquivo | PDF com senha | falhar na hora: repetir dá no mesmo |
| Do sistema | banco fora do ar, falta de memória | tentar de novo, até 3 vezes |

O limite importa. Um arquivo que derruba o worker o derrubaria para sempre (*poison message*).

---

## 3. Passo a passo

### 3.1 A migration `0014`

Quatro colunas: `status`, `error`, `attempts` e `reserved_until`. Regras do banco impedem combinações sem sentido, como
`ready` sem texto. Documentos antigos sem vetores vão para a fila e são preparados sozinhos.

O índice da fila é **parcial**: guarda só o que está esperando. Continua pequeno com um milhão de documentos prontos.

### 3.2 Reservar (`app/services/processing.py`)

```python
oldest = (
    select(Document.id)
    .where(or_(Document.status == "queued", expired))
    .order_by(Document.created_at, Document.id)
    .limit(1)
    .with_for_update(skip_locked=True)
)
```

O prazo usa `now()` **do banco**. Relógios de computadores diferentes discordam.

A transação termina logo após a reserva. Trancar a linha por minutos prenderia uma conexão e impediria a exclusão.

### 3.3 Trabalhar e renovar ao mesmo tempo

```python
async with create_task_group() as group:
    group.start_soon(_keep_reserved, factory, job, group.cancel_scope)
    await _prepare(factory, embedder, job)
```

Se a renovação descobre que o documento foi excluído, cancela o trabalho. Não faz sentido gastar minutos com ele.

### 3.4 Salvar tudo ou nada

Status, texto e trechos vão na mesma transação. A busca nunca encontra meio documento.

### 3.5 O processo (`app/worker.py`)

- Sem trabalho, olha a fila a cada segundo.
- Ao receber `SIGTERM`, devolve o documento à fila **sem gastar uma tentativa**: atualizar o sistema não é culpa do
  arquivo.
- A cada 5 segundos, atualiza a data de um arquivo. O Docker usa essa data para saber se ele está vivo.
- Não recebe a `VAULT_KEYS`. Ele abre arquivos de desconhecidos e não precisa das chaves de ninguém.

### 3.6 O que mudou na API

`POST /agents/{id}/documents` devolve o documento com `"status": "queued"`. Extensão, tamanho e conteúdo continuam
conferidos na hora. "PDF sem texto" e "arquivo danificado" agora aparecem depois, em `error`.

---

## 4. Como testar

```bash
make up
```

```bash
docker compose logs worker --follow
```

Fizemos o teste mais cruel com contêineres reais, `kill -9` no meio de um documento:

| Momento | O que aconteceu |
|---|---|
| 0 s | três envios, cada um respondido em até 0,03 s |
| 4 s | `livro.md` em processamento; worker morto |
| 8 s | worker novo pega o `PLANO.md`, porque a reserva do primeiro ainda vale |
| 72 s | os dois prontos, e o PDF danificado com `unreadable_file` |

---

## 5. Erros comuns / armadilhas

- **`BackgroundTasks` para trabalho importante.** Se a API reinicia, a tarefa some e ninguém fica sabendo.
- **Trancar a linha durante o trabalho.** Funciona no teste e esgota as conexões em produção.
- **Esquecer o worker lento.** Nossos testes passavam **sem** a proteção da seção 2.4. Só um defeito injetado de
  propósito mostrou que faltava o caso dos dois trabalhando ao mesmo tempo.
- **Tentar para sempre.** Sem limite, um arquivo ruim trava a fila.
- **Achar que a fila entrega exatamente uma vez.** Ela pode entregar duas. O resultado é que precisa ser o mesmo.

**Limites conhecidos:** a fila é única, então quem envia muitos arquivos atrasa os outros. Depois de uma queda, o
trabalho recomeça do zero.

---

## 6. Perguntas de entrevista

**Por que não usar Redis e Celery?**
Porque o Postgres já estava lá, e o volume é baixo. Arquivo e tarefa são salvos na mesma transação e nunca discordam.

**O que faz o `SKIP LOCKED`?**
Pula linhas trancadas por outra transação. Vários workers consomem a fila sem esperar um pelo outro.

**Como você detecta um worker morto?**
Pela reserva com prazo. Quem está vivo renova. Se o prazo vence, outro assume.

**O que é um fencing token?**
Um número que cresce a cada reserva. Impede que um worker atrasado salve por cima do atual.

**O que é uma poison message?**
Uma tarefa que sempre derruba quem a processa. A solução é limitar as tentativas.

---

## 7. Para ir além

- Rode com dois workers e veja os documentos sendo divididos:
  `docker compose up --scale worker=2 --detach`.
- Pesquise `LISTEN/NOTIFY`, com que o Postgres avisa o worker em vez de ele perguntar a cada segundo.
- Pense em como dividir a fila de forma justa entre usuários.
