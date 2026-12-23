# Fase 2 · Etapa 09 — Telas: documentos e citações clicáveis

## 1. Objetivo

Dar ao agente uma aba **Documentos**, para enviar, acompanhar, conferir e apagar arquivos sem usar a API. No chat, clicar no
número de uma citação abre o trecho.

**O que você vai aprender:** como enviar arquivos pelo navegador, como mostrar um trabalho que acontece em segundo plano e
como explicar erros de um jeito que ajuda.

---

## 2. Conceitos

### 2.1 Enviar não é estar pronto

O envio termina em segundos, mas o documento ainda espera o worker (Etapa 05). Se a tela dissesse só "enviado", a pessoa
perguntaria ao agente e receberia "não encontrei". Por isso há quatro estados: **Na fila**, **Lendo…**, **Pronto** e **Falhou**.

### 2.2 Como a tela fica sabendo

| Opção | Como é | Para nós |
|---|---|---|
| **Perguntar de tempos em tempos** (*polling*) | A tela pede a lista a cada 2 s | ✅ simples, e só acontece durante a leitura |
| SSE | O servidor avisa quando muda | Mais uma conexão aberta por pessoa |
| WebSocket | Canal nos dois sentidos | Exagero para isto |

O cuidado é **parar**: quando nenhum documento está esperando, a tela não pergunta mais.

### 2.3 Quem manda é o servidor

Depois de enviar ou apagar, a tela não altera a lista por conta própria: ela pede de novo. Assim, o que aparece é sempre o que
existe.

---

## 3. Passo a passo

### 3.1 Envio (`src/lib/documents.ts` e `src/lib/api.ts`)

O arquivo vai em um `FormData`. Nesse caso, **não** escrevemos o cabeçalho `Content-Type`: ele leva um separador que só o
navegador conhece.

Antes de enviar, a tela verifica extensão, tamanho e arquivo vazio. É só para responder mais rápido. A API confere tudo de novo.

### 3.2 A lista (`use-documents.ts`)

```ts
if (list.some(({ status }) => status === "queued" || status === "processing")) {
  timer = setTimeout(load, POLL_MS);
}
```

- **`setTimeout`, não `setInterval`:** a próxima pergunta só é marcada depois da resposta. Uma API lenta não acumula pedidos.
- **Se a rede cai**, a lista antiga continua na tela, com um aviso, e a tela tenta a cada 5 s.
- **`refresh` cancela o pedido anterior.** Sem isso, uma resposta atrasada traria de volta um documento já apagado.

### 3.3 A aba (`agent-documents.tsx`)

- **Um arquivo por vez.** Cada erro aparece com o nome do arquivo, e um arquivo ruim não impede os outros.
- **Soltar fora da caixa não faz nada.** O normal do navegador é abrir o arquivo no lugar da página, e a pessoa perderia o que digitou.
- **A aba é escondida, não removida.** O envio continua se a pessoa for para outra aba.

### 3.4 Cada documento (`document-item.tsx`)

- **Falhas explicadas:** "O arquivo tem senha", "Nenhum texto encontrado".
- **Páginas sem texto:** provavelmente escaneadas. A pessoa sabe o que o agente não sabe.
- **Ver texto:** mostra o que foi lido. É a primeira coisa a olhar quando a resposta sai errada.
- **Apagar pede confirmação** e avisa que trechos já citados continuam nas conversas antigas.

### 3.5 Citações clicáveis (`markdown.tsx`)

O número virou um botão. Ele fica dentro do Markdown, longe da lista de fontes. Um **contexto** do React leva o clique até a
mensagem, que abre o trecho e põe o foco nele. Quem usa teclado ou leitor de tela continua dali.

---

## 4. Como testar

```bash
make check
```

No navegador: abra um agente → **Documentos** → envie um PDF e espere **Pronto**. Depois tente uma foto, o mesmo arquivo duas
vezes e um PDF com senha.

Injetamos 14 defeitos. Um escapou: a tela enviava um formulário **vazio**, e nenhum teste percebia, porque só contavam os pedidos.
Agora um teste confere o arquivo enviado.

---

## 5. Erros comuns / armadilhas

- **Escrever o `Content-Type` à mão com `FormData`.** O servidor não consegue separar as partes.
- **Não limpar o campo de arquivo.** Escolher o mesmo arquivo de novo não faria nada.
- **Perguntar para sempre.** Uma aba esquecida aberta viraria milhares de pedidos.
- **Confiar na checagem da tela.** Qualquer um chama a API direto.
- **Testar só que "algo foi enviado".** Confira o quê.

**Limites conhecidos:** não há porcentagem no envio. Se o worker estiver parado, o documento fica em "Na fila" sem explicação.
Fechar a página cancela os arquivos que ainda não foram enviados.

---

## 6. Perguntas de entrevista

**Polling ou SSE para acompanhar uma tarefa?**
Polling quando a espera é curta e poucos segundos de atraso não importam. SSE quando há muitos eventos, como o texto do chat.

**Como evita que uma resposta antiga sobrescreva a nova?**
Cancelo o pedido anterior com `AbortController` antes de fazer outro.

**Por que validar no cliente se o servidor valida?**
No cliente é conforto: resposta imediata. No servidor é segurança.

**Como torna um clique acessível?**
Uso um `button` de verdade, com nome claro ("Ver fonte 2"), e levo o foco para o que abriu.

---

## 7. Para ir além

- Mostre a porcentagem do envio. Pesquise `XMLHttpRequest.upload.onprogress`: por que o `fetch` não oferece isso?
- Avise quando um documento passa muito tempo na fila.
- Pesquise atualização otimista (*optimistic UI*). Quando vale a pena mudar a tela antes da resposta?
