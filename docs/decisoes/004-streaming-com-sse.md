# ADR 004 — Streaming com SSE, e sair da página interrompe a resposta

- **Status:** aceita
- **Data:** 2026-12-23
- **Fase:** 1, impacta a Fase 7 (widget e demo pública)

## Contexto

O texto precisa chegar ao navegador enquanto o modelo escreve, e a pessoa precisa poder parar.

## Decisão 1: SSE

| | Consultas repetidas | WebSocket | SSE |
|---|---|---|---|
| Direção | pergunta e resposta | dos dois lados | do servidor para a tela |
| Funciona sobre HTTP comum | ✅ | exige outro protocolo | ✅ |
| Atraso | alto | baixo | baixo |
| Complexidade | baixa | alta | baixa |

Só o servidor precisa enviar aos poucos; a mensagem do usuário é um `POST` comum. Escolhemos SSE.

## Decisão 2: fechar a conexão é parar

Não há uma rota "parar". A tela fecha a conexão, e o servidor fecha a do provedor. A alternativa seria
continuar gerando em segundo plano, para a pessoa poder voltar depois, com uma fila e um lugar para
guardar o texto parcial.

## Consequências

- ➕ Sair da página não deixa uma resposta sendo gerada sem ninguém ler.
- ➕ O texto já escrito fica salvo, e o modelo sabe até onde foi.
- ➖ Uma queda de internet também interrompe a resposta. Se isso incomodar no celular, avaliaremos a
  geração em segundo plano com o Redis, que chega na Fase 2.
- ➖ O custo de uma resposta interrompida fica desconhecido (`NULL`), e a soma dos custos fica abaixo
  do gasto real. O painel da Fase 6 precisa mostrar quantas estão nessa situação.
