# 02 — Como um chat com LLM funciona por dentro

- **Fase:** 1 (agente simples)
- **Status:** rascunho

## Texto

O modelo de IA não lembra de nada do que você disse.

Descobri isso na prática, construindo um chat do zero no meu projeto de estudo.

Fiz a mesma pergunta em duas conversas: "Qual é o meu nome?"

Na primeira, eu tinha me apresentado quatro mensagens antes. Resposta: "Seu nome é Ana, como você me disse no começo da nossa conversa."

Na segunda, era a primeira mensagem. Resposta: "Não tenho acesso ao seu nome."

Mesmo modelo, mesma configuração. A diferença? Na primeira, meu código reenviou a conversa inteira.

É assim que a memória funciona: a cada mensagem, o modelo relê tudo desde o início.

E isso aparece na conta. O que enviei ao modelo em cada pergunta:

1ª: 109 tokens
2ª: 172
3ª: 284
4ª: 474
5ª: 626

A quinta pergunta tinha cinco palavras. A entrada foi quase 6 vezes a da primeira.

Por isso conversas longas ficam mais caras, e por isso todo chat precisa decidir o que esquecer. No meu, vão só as últimas 40 mensagens.

O que parece memória é, na verdade, uma decisão de engenharia, com custo e limite.

Se você usa IA em um produto: sabe quantas mensagens antigas vão junto em cada pergunta?

#AIEngineering #LLM #Python #Claude #AprendendoEmPúblico

## Primeiro comentário

Código e tutorial de cada etapa: https://github.com/LuanPetruitis/agent-studio

## Imagem sugerida

Dois prints do chat lado a lado, com a mesma pergunta e as duas respostas.

Alternativa: um gráfico de barras com os cinco valores de tokens.

## De onde vêm os números

Teste real em 23/12/2026, com Claude Haiku 5.5, pela API do projeto. As cinco respostas custaram
US$ 0,00058 no total. Os tokens contam a configuração do agente, o histórico e a pergunta.

## Antes de publicar

- Refaça as duas conversas para tirar os prints. Os números vão variar um pouco: atualize o texto.
- "Não lembra de nada" vale para o modelo. Alguns produtos guardam memória entre conversas, mas são eles
  que a reenviam. É uma boa resposta se alguém comentar.
- Reescreva o que não soar como você.
