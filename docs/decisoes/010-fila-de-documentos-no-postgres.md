# ADR 010 — Fila de documentos no Postgres, com um worker separado

- **Status:** aceita
- **Data:** 2026-12-23
- **Fase:** 2

## Contexto

Gerar os vetores leva até 0,5 s por trecho. Um documento grande tem mais de 2.000 trechos: ninguém espera isso em uma
requisição, e uma queda no meio perderia tudo.

## Opções consideradas

| | Prós | Contras |
|---|---|---|
| `BackgroundTasks` do FastAPI | nada a instalar | se a API reinicia, o trabalho some sem aviso; disputa processador com as respostas |
| Celery ou RQ, com Redis | maduro, com painel | mais um serviço; arquivo no Postgres e tarefa no Redis podem discordar |
| **Tabela do Postgres como fila** | arquivo e tarefa salvos juntos; nada a instalar | o código da reserva é nosso; não serve para milhares de tarefas por segundo |

## Decisão

- A tabela `documents` é a fila. O status vai de `queued` a `processing` e termina em `ready` ou `failed`.
- `FOR UPDATE SKIP LOCKED` entrega um documento diferente a cada worker.
- A reserva dura 1 minuto e é renovada a cada 15 segundos. Se vencer, outro worker assume.
- O número da tentativa identifica o dono. Quem perdeu a reserva não consegue salvar.
- Problema do arquivo falha na hora. Problema do sistema é tentado até 3 vezes.
- O worker é outro processo e outro contêiner, sem porta e sem acesso à chave do cofre.

## Consequências

- ➕ O envio responde em centésimos de segundo, e um reinício não perde documentos.
- ➕ Mais velocidade: `docker compose up --scale worker=2 --detach`.
- ➖ Cada worker usa cerca de 1,1 GB de memória depois do primeiro documento.
- ➖ Depois de uma queda, o documento espera a reserva vencer: até 1 minuto.
- ➖ O trabalho recomeça do zero, porque nada parcial é salvo.
- ➖ A fila é única, por ordem de chegada: um usuário com muitos arquivos atrasa os outros.
