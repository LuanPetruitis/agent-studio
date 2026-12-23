# 03 — Demonstração do Agent Studio

- **Fase:** 1 (agente simples)
- **Status:** agendado no LinkedIn, aprovado pelo Luan
- **Data:** quarta-feira, 30/12/2026, às 9h
- **Vídeo:** `docs/linkedin/midia/03-demonstracao.mp4` (64 s, 1920×1080, sem som, com legendas; fica só no
  computador, fora do git)

## Texto

Em 1 minuto, este vídeo mostra um agente de IA sendo criado, testado e ajustado. Sem escrever código.

É o Agent Studio, o projeto que estou construindo em público para aprender AI Engineering.

O objetivo do produto: qualquer pessoa criar um agente que atende, consulta documentos e usa sistemas da empresa.

O meu objetivo: entender cada peça a ponto de saber explicar. Por isso, falo direto com a API do modelo, sem framework de agentes.

Os conceitos que aparecem no vídeo:

🔹 System prompt: as regras do agente, que o modelo lê antes de cada resposta.

🔹 Streaming: o texto aparece enquanto é escrito, e a espera parece menor.

🔹 Memória: o modelo não guarda nada. Quem lembra é o sistema, que reenvia o histórico a cada mensagem.

🔹 Tokens e custo: como o histórico vai junto, conversas longas custam mais. Cada resposta mostra o preço.

🔹 Versões: cada mudança no prompt fica salva, para comparar e voltar atrás.

Como foi construído:

⚙️ Backend: Python com FastAPI, e streaming via SSE
🖥️ Frontend: Next.js, React, TypeScript e Tailwind
🗄️ Banco: PostgreSQL, já com pgvector para a fase de RAG
🤖 IA: API da Anthropic (Claude), atrás de uma interface própria, para receber outros provedores
🧪 Qualidade: mais de 250 testes, Docker Compose e CI no GitHub Actions

O que vem agora:

→ Claude, ChatGPT ou Gemini, com a chave de cada usuário
→ RAG, para responder com base em documentos
→ Ferramentas, para o agente consultar APIs
→ Evals, para medir se uma mudança melhorou mesmo
→ Canais, para o mesmo agente atender fora desta tela: em um site ou no WhatsApp, por exemplo

Uso o Claude Code como tutor e par de programação. Cada etapa vira um capítulo aberto, com o que deu errado também.

O link do código está no primeiro comentário.

Se você pudesse criar um agente hoje, que tarefa daria a ele?

#AIEngineering #LLM #FastAPI #NextJS #AprendendoEmPúblico

## Primeiro comentário

Código e tutorial de cada etapa: https://github.com/LuanPetruitis/agent-studio

## Título do vídeo

Criando um agente de IA sem escrever código

## Roteiro do vídeo

| Tempo | Cena | Legenda |
|---|---|---|
| 0:00 | Abertura | Criando um agente de IA sem escrever código |
| 0:03 | Criar a "Bia", da pousada | Um agente nasce em uma tela |
| 0:11 | Escrever as regras e escolher o modelo | As instruções viram o system prompt |
| 0:20 | Primeira pergunta | Streaming: o texto chega aos poucos |
| 0:29 | Números da resposta | Cada resposta mostra quanto custou |
| 0:33 | "Você lembra o meu nome?" | O modelo não tem memória |
| 0:40 | Mudar o tom e comparar | Prompt também é código |
| 0:51 | Lista de conversas | Conversas ficam guardadas |
| 0:58 | Fechamento | Próximos passos e link do repositório |

As respostas são reais, do Claude Haiku 5.5. A pousada e os outros agentes são fictícios, em um banco
separado: nenhum dado do Luan aparece.

## Checklist

- [x] Vídeo, texto, data e hora aprovados
- [x] Commits no GitHub, para o link mostrar a versão do vídeo
- [x] Post agendado
- [ ] Depois que o post sair: publicar o primeiro comentário, com o link
