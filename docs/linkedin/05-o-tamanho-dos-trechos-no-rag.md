# 05 — O tamanho dos trechos no RAG

- **Fase:** 2 (RAG)
- **Status:** rascunho
- **Publicar depois do post 04**, que termina anunciando este assunto

## Texto

Escolhi o tamanho dos trechos do meu RAG no chute. Quando medi, o chute perdeu.

RAG é dar documentos para a IA consultar antes de responder. Só que ela não recebe o documento inteiro: ele é cortado em trechos, e uma busca escolhe quais enviar.

No Agent Studio, meu projeto de estudo, comecei com 1.600 caracteres por trecho. Parecia razoável.

Depois escrevi 48 perguntas com resposta conhecida, sobre 41 documentos do projeto, e comparei:

🔹 1.600 caracteres: trecho certo em 1º lugar em 48% das perguntas
🔹 800 caracteres: 56%

Por quê? Cada trecho vira um vetor, que resume o seu significado. Um trecho com cinco assuntos vira a média dos cinco e não representa bem nenhum.

Três coisas que aprendi no caminho:

1. O gabarito também erra. Um terço dos "erros" era resposta certa que eu não tinha anotado.

2. Compare com a mesma quantidade de texto. Cinco trechos grandes sempre parecem melhores que cinco pequenos, porque levam mais conteúdo.

3. Desconfie de diferença pequena. Foram 4 perguntas a mais, e nenhuma a menos. É um bom sinal, não uma prova.

800 não é um número mágico. É o que funcionou com os meus documentos e as minhas perguntas. O que vale copiar é o teste.

Como você escolheu o tamanho dos trechos no seu projeto: mediu ou seguiu um tutorial?

#AIEngineering #RAG #LLM #Embeddings #Python

## Primeiro comentário

Código, perguntas e tutorial de cada etapa: https://github.com/LuanPetruitis/agent-studio

## Imagem sugerida

Um gráfico de barras com "certo em 1º lugar" para 400, 800, 1.600 e 3.000 caracteres: 52%, 56%, 48% e 48%.

Alternativa: print do chat com uma citação aberta, mostrando o trecho de onde veio a resposta.

## De onde vêm os fatos

- Tamanhos e porcentagens: [ADR 012](../decisoes/012-trechos-de-800-caracteres.md) e
  [capítulo da Etapa 07](../tutorial/fase-02-etapa-07-medicao-da-busca.md).
- "Um terço dos erros": mesmo capítulo, seção 3.3. O acerto entre os 5 primeiros foi de 48% para 65% só corrigindo o gabarito.
- Para repetir: `make measure-search`, ou com `--sizes 1600:200 800:100` para comparar os tamanhos.

## Antes de publicar

- Se perguntarem por que não 400: o resultado foi parecido, e trechos curtos demais podem perder o contexto.
- Se perguntarem da margem de erro: com 48 perguntas, ela passa de 10 pontos para cada lado.
- As perguntas foram escritas por quem conhece os documentos, que são técnicos. Não prometa o mesmo ganho em outros casos.
- Reescreva o que não soar como você.
