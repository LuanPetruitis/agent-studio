# 01 — Começando um projeto público de AI Engineering

- **Fase:** 0 (base)
- **Status:** rascunho

## Texto

Quebrei meu próprio código 6 vezes de propósito. Foi a melhor parte da semana.

Comecei um projeto público para aprender AI Engineering: o Agent Studio, uma plataforma para criar agentes de IA sem escrever código.

E a primeira fase não tem nenhuma IA.

Parece estranho, mas a resposta de um LLM varia a cada chamada. Se a base também for instável, como vou saber se uma mudança no prompt melhorou alguma coisa?

Então comecei pela fundação: FastAPI, Next.js, Postgres com pgvector, Docker e CI.

Com 18 testes passando no backend, veio a dúvida: eles prestam?

Inseri 6 defeitos, um por vez. "Sempre responder que está tudo bem." "Mostrar a senha do banco no erro."

Os testes pegaram os 6. Mas o verificador de tipos, no modo mais rigoroso, deixou passar um que deveria ter visto. Faltava uma linha de configuração.

O defeito não estava no meu código. Estava na ferramenta em que eu confiava.

O nome disso é teste de mutação, e a ideia vale em dobro para IA: antes de confiar na nota de uma avaliação, veja se ela cai quando a resposta é ruim.

Uso o Claude Code como tutor e par de programação, e cada etapa vira um capítulo de estudo aberto no repositório.

Próximo passo: o primeiro agente, com streaming.

Você já testou os seus testes?

#AIEngineering #Python #FastAPI #LLM #AprendendoEmPúblico

## Primeiro comentário

Código e tutorial de cada etapa: https://github.com/LuanPetruitis/agent-studio

## Imagem sugerida

A tabela "Defeito inserido × pytest × mypy" da seção 4.2 da
[Etapa 05](../tutorial/fase-00-etapa-05-testes-qualidade.md), com a última linha destacada.

Alternativa: print da página de status com os três itens no ar, ao lado do CI verde.

## Antes de publicar

- Ajuste "da semana" ao tempo real e reescreva o que não soar como você.
- Decida se quer manter a frase sobre o Claude Code. Ela está aqui por transparência.
- Confira se o selo do CI está verde no README, porque é o que as pessoas vão abrir.
