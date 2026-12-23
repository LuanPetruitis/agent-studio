# Fase 1 · Etapa 11 — Revisão da fase

## 1. Objetivo

Ligar as dez etapas em uma visão só, corrigir o que aparece quando as partes se juntam e treinar a
explicação.

**O que você vai aprender:** a seguir uma mensagem de ponta a ponta e a revisar um sistema, não só um
arquivo.

---

## 2. Conceitos

### 2.1 O que existe agora

```
navegador ──► frontend (Next.js)      agentes, conversas, versões
    │
    └── POST /conversations/{id}/messages
              │
              ▼
         backend (FastAPI) ──► LLMClient ──► Anthropic
              │                               │
              │ ◄──── pedaços de texto ───────┘
              ▼
         Postgres   agents · agent_versions · conversations · messages
```

### 2.2 As ideias que se repetem

1. **O modelo não tem estado.** Memória, versão e limite são problemas nossos.
2. **O servidor é a fonte da verdade.** A tela mostra o que ele salvou.
3. **Nada é sobrescrito.** Versões só crescem, e cada conversa sabe a sua.
4. **O provedor fica atrás de uma interface.** É o que permite testar sem gastar e trocar depois.
5. **Texto de modelo é entrada não confiável.**

### 2.3 Por que revisar a fase inteira

Cada etapa foi testada sozinha. Os defeitos que restam moram **entre** elas: um código de erro com dois
significados, uma chamada a mais que pode falhar depois de o dinheiro já ter sido gasto.

---

## 3. Passo a passo

### 3.1 O caminho de uma mensagem

Tente explicar cada passo **antes** de abrir a etapa indicada.

1. Você escreve e aperta Enter. Se a conversa é nova, ela é criada agora. *(07)*
2. O backend confere o espaço, o agente e a versão da conversa. *(02, 04)*
3. Um único `UPDATE` reserva a conversa. Uma segunda mensagem ao mesmo tempo recebe 409. *(04)*
4. As últimas 40 mensagens são lidas, e a conexão com o banco é **devolvida** antes da parte lenta. *(04, 05)*
5. A configuração vira o system prompt, sempre igual para a mesma versão. *(03)*
6. O modelo responde em pedaços, e cada um vira um evento SSE. *(05)*
7. A tela junta os pedaços e formata o texto, sem imagens. *(07, 09)*
8. No fim, pergunta e resposta são salvas **juntas**, com tokens, tempo e custo. *(04)*
9. O evento `done` traz a resposta salva, que substitui os pedaços. *(05, 07)*

### 3.2 Os dois defeitos da revisão

**Um 409 com dois significados.** "Agente arquivado" e "ainda respondendo" usavam o mesmo status, e o
chat sempre explicava o segundo. Agora cada um tem um `code`, como os erros do provedor.

**A pergunta devolvida depois de respondida.** Terminada a resposta, a tela baixava a conversa de novo.
Se *essa* chamada falhasse, o chat devolvia a pergunta, e reenviar **cobraria outra vez**.

A correção foi remover código: o `done` já trazia a resposta. A chamada que não existe não falha.

---

## 4. Como testar

**O sistema:**
```bash
make up       # tudo saudável
make check    # 156 testes no backend, 103 no frontend
```
A cada push, o CI sobe o projeto do zero a partir de um clone limpo.

**Você.** Marque o que consegue explicar em um minuto, sem consultar:

- [ ] Por que cada mensagem de uma conversa custa mais que a anterior.
- [ ] A diferença entre system prompt e mensagem do usuário.
- [ ] O que são `stop_reason`, `max_tokens` e effort.
- [ ] Por que o streaming melhora a experiência sem acelerar a resposta.
- [ ] O que acontece no servidor quando você clica em Parar.
- [ ] Por que restaurar uma versão cria outra.
- [ ] Como os testes rodam sem chamar o modelo.
- [ ] Como uma imagem em Markdown pode vazar uma conversa.

---

## 5. Erros comuns / armadilhas

Os tropeços **reais** desta fase:

| O que aconteceu | Lição | Etapa |
|---|---|---|
| O chat dizia "provedor sobrecarregado", mas era a internet | um erro mal nomeado manda você para o lugar errado | 07 |
| Um teste passou, e o defeito continuava lá | em falha intermitente, meça várias vezes | 07 |
| A tela perdia a conversa ao sair | teste navegando, não só o componente | 07 |
| Restaurar repetiria um número de versão | releia a decisão antes de implementá-la | 08 |
| Uma chamada extra podia causar cobrança dupla | menos chamadas, menos falhas | 11 |

---

## 6. Perguntas de entrevista

1. **Me conte sobre um projeto seu.** Um roteiro de um minuto:
   *"O Agent Studio é uma plataforma para criar agentes de IA sem código. Já dá para criar agentes,
   conversar com streaming, ver o custo de cada resposta e comparar versões do prompt. O backend é
   FastAPI, o frontend é Next.js, e o loop com o modelo é escrito à mão, sem framework, para eu entender
   cada parte. Os próximos passos são vários usuários e provedores, e depois RAG."*
2. **Como funciona a memória de um chatbot?**
   O histórico é reenviado a cada mensagem. No nosso teste, a entrada foi de 109 para 626 tokens em
   cinco perguntas. Por isso há um limite de mensagens.
3. **Qual foi o defeito mais difícil?**
   O erro de conexão. A mensagem culpava o provedor, e um teste isolado passava. Só medindo várias vezes,
   por IPv4 e IPv6, a causa apareceu.
4. **Como você testa algo que responde diferente a cada vez?**
   Separando as partes. O código em volta usa um modelo falso e é determinístico. A qualidade das
   respostas é outro problema, e pede evals (Fase 4).
5. **O que falta para produção?**
   Login, limite de gasto, retenção de dados e avaliação de qualidade. Hoje há um só espaço de trabalho.

---

## 7. Para ir além

**O que vem na Fase 1.5:** login, um espaço para cada usuário, e cada um com a própria chave de Claude,
ChatGPT ou Gemini. Entram autenticação, criptografia de segredos e as diferenças entre as APIs.

**Para se preparar:**
- Leia sobre hash de senha (Argon2) e a diferença entre **hash** e **criptografia**.
- Compare a Messages API da Anthropic com a Responses API da OpenAI: onde fica o system prompt?

**Desafio:** explique a alguém, em dois minutos e sem termos técnicos, por que o ChatGPT "lembra" do que
você disse.
