# 04 — Um agente, três provedores

- **Fase:** 1.5 (usuários e provedores)
- **Status:** rascunho
- **Publicar só depois do post 03**, de 30/12/2026, que anuncia este assunto

## Texto

Trocar de modelo de IA parece mudar uma linha de código. Não é.

No Agent Studio, meu projeto de estudo, cada agente agora pode usar Claude, ChatGPT ou Gemini. Escrevi as três integrações à mão para entender o que muda.

Os nomes dos campos foram a parte fácil. O difícil foi o comportamento:

🔹 Tokens de raciocínio: o Gemini conta separado, mas cobra como saída. No exemplo da documentação são 90 tokens de texto e 245 de raciocínio. Quem lê só o primeiro número vê cerca de um quarto do custo da saída.

🔹 Recusas: quando o filtro de segurança bloqueia uma mensagem, o Claude devolve uma resposta. O Gemini devolve um erro.

🔹 Privacidade: nas APIs que usei da OpenAI e do Google, a conversa fica guardada por padrão, para ser retomada depois. Dá para desligar com um parâmetro.

🔹 Documentação: testei uma chave inválida no Gemini. O erro veio com outro código e outro formato.

A solução foi um adaptador por provedor. Cada um traduz o significado, não só o formato. O resto do sistema nem sabe quem respondeu.

E cada usuário usa a própria chave, criptografada. Não existe chave reserva: alguém pagaria sem saber.

Próximo passo: RAG, para o agente responder com base em documentos.

Se você já trocou de provedor em um projeto, o que quebrou primeiro?

#AIEngineering #LLM #Claude #ChatGPT #Gemini

## Primeiro comentário

Código e tutorial de cada etapa: https://github.com/LuanPetruitis/agent-studio

## Imagem sugerida

Print do formulário do agente com a lista de modelos aberta, mostrando os três grupos.

Alternativa: a tabela "Os três lado a lado", do capítulo da Etapa 07.

## De onde vêm os fatos

- Tokens (90 e 245), recusas e armazenamento: documentação oficial de cada API, lida em 23/12/2026.
- Erro do Gemini: pedido real com uma chave inventada, em 23/12/2026.
- Os detalhes estão nos capítulos das etapas 06, 07 e 08.

## Antes de publicar

- Converse uma vez com cada provedor, usando chaves reais. Isso ainda não foi feito, e o texto diz que os três
  funcionam no projeto.
- Se quiser um post mais forte, faça a mesma pergunta aos três e troque um dos itens por tempo, tokens e custo.
- Se comentarem sobre privacidade: desligar o armazenamento (`store=False`) não apaga os registros que os provedores
  podem manter por um tempo, para detectar abuso. Confira também se as regras continuam iguais.
- Reescreva o que não soar como você.
