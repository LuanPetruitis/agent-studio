# Fase 1.5 · Etapa 09 — Revisão da fase

## 1. Objetivo

Ligar as oito etapas em uma visão só, corrigir o que aparece quando elas se juntam e treinar a explicação.

**O que você vai aprender:** a seguir uma chave do cadastro até o provedor e a revisar segurança provocando
o sistema, não só lendo o código.

---

## 2. Conceitos

### 2.1 O que existe agora

```
navegador ── cookie de sessão ──► backend
                                    │
             quem é? ──► usuário ──► espaço de trabalho ──► agentes, conversas, chaves
                                    │
             agente ──► modelo ──► provedor ──► chave do dono ──► cofre
                                    │
                      ┌─────────────┼─────────────┐
                      ▼             ▼             ▼
                  Anthropic       OpenAI        Google
```

### 2.2 As ideias que se repetem

1. **Uma só porta.** Todo dado passa pelo filtro do espaço de trabalho.
2. **Guardar o mínimo.** Da senha, só o hash. Da sessão, só o hash. Da chave, o texto criptografado.
3. **Segredo não vai para lugar nenhum:** nem log, nem endereço, nem mensagem de erro, nem resposta da API.
4. **Diferenças ficam no adaptador.** O resto do sistema conhece um só contrato.
5. **Nada lento segura uma conexão do banco.**

### 2.3 Revisar é provocar

Ler o código levanta suspeitas, e um teste rápido diz quais são reais. Nesta revisão foram quatro suspeitas:
três viraram correções, e uma estava errada.

---

## 3. Passo a passo

### 3.1 O caminho de uma chave

Tente explicar cada passo **antes** de abrir a etapa indicada.

1. Você entra. O navegador recebe um cookie que o JavaScript não consegue ler. *(01, 03)*
2. Você cola a chave. O backend pergunta ao provedor se ela funciona. *(05)*
3. Ela é criptografada e presa ao seu espaço e ao provedor. *(04)*
4. A tela só vê os 4 últimos caracteres. *(05)*
5. Você manda uma mensagem. O modelo do agente define o provedor. *(08)*
6. O backend busca a chave **do seu espaço** e a decifra. *(02, 04, 08)*
7. O adaptador traduz o pedido e a resposta. *(06, 07)*
8. O cliente é fechado no fim da resposta. *(08)*

### 3.2 Os três defeitos da revisão

**O login segurava uma conexão do banco.** Conferir uma senha é lento de propósito. Durante esse tempo, o
login mantinha uma conexão reservada, e são no máximo 15. Muitos logins ao mesmo tempo deixariam **todo** o
sistema esperando. As conversas e o cadastro de chaves já devolviam a conexão antes da parte lenta, e o login
não.

```python
user = await session.scalar(select(User).where(User.email == email))
await session.commit()  # devolve a conexão antes do hash
```

**O erro do banco mostrava os dados.** Quando uma consulta falha, o SQLAlchemy escreve os valores dela no erro:
hash de senha, texto de conversa. E erros vão para o log. Uma opção resolve:

```python
create_async_engine(..., hide_parameters=True)
```

**Meio caractere derrubava o cadastro.** O JSON aceita `"\ud800"`, que é metade de um caractere. Ele não vira
bytes, e o hash falhava com erro 500. As mensagens já eram protegidas, mas a senha usa outro tipo, `SecretStr`.
Agora a resposta é 422.

### 3.3 A suspeita errada

"İ" minúsculo tem dois caracteres no Python. Se o Postgres discordasse, o cadastro falharia. Testamos nove
e-mails estranhos, e todos funcionaram. Nada foi mudado.

---

## 4. Como testar

**O sistema:**
```bash
make up       # tudo saudável
make check    # 385 testes no backend, 142 no frontend
```

**Você.** Marque o que consegue explicar em um minuto, sem consultar:

- [ ] A diferença entre hash e criptografia, e por que a chave de API não pode ser um hash.
- [ ] Por que o hash de senha é lento e o do token de sessão é rápido.
- [ ] Autenticação × autorização.
- [ ] Por que responder 404, e não 403, para o agente de outra pessoa.
- [ ] O que alguém consegue fazer com uma cópia do banco. E com uma cópia do banco e do `.env`.
- [ ] Três diferenças entre as APIs de Claude, ChatGPT e Gemini que não são só nomes de campos.
- [ ] Por que não existe chave reserva do servidor.

---

## 5. Erros comuns / armadilhas

Os tropeços **reais** desta fase:

| O que aconteceu | Lição | Etapa |
|---|---|---|
| A mensagem de erro da OpenAI repete parte da chave | registre o código do erro, não o texto | 05, 06 |
| O erro real do Gemini era diferente do documentado | provoque o erro e guarde a resposta como teste | 07 |
| Um teste consultava a tabela que deveria conferir | o valor esperado precisa vir de fora do código | 08 |
| Uma regra valia em dois lugares e faltava no terceiro | ao criar uma regra, procure todos os lugares dela | 09 |

**O que ainda falta para abrir ao público:**

- limite de tentativas de login;
- confirmação de e-mail e recuperação de senha;
- limite de gasto por agente (Fase 5);
- uma resposta real do ChatGPT e do Gemini, que exige chaves válidas;
- esconder também o detalhe que o próprio Postgres acrescenta a alguns erros: ele pode mostrar a linha recusada.

---

## 6. Perguntas de entrevista

1. **Me conte sobre um projeto seu.** O roteiro de um minuto, atualizado:
   *"O Agent Studio é uma plataforma para criar agentes de IA sem código. Cada pessoa tem sua conta, cadastra as
   próprias chaves e escolhe entre Claude, ChatGPT e Gemini. As chaves são criptografadas, e cada provedor fica
   atrás de um adaptador escrito à mão. O próximo passo é RAG."*
2. **Como você garante o isolamento entre clientes?**
   Um filtro único por espaço de trabalho e um teste que percorre todas as rotas com duas contas. Uma rota nova
   entra nele sozinha.
3. **Por que não usar uma biblioteca que já fala com todos os provedores?**
   Para produção, eu avaliaria uma. Aqui, escrever os adaptadores mostrou o que elas escondem: contagem de
   tokens, recusas e dados guardados por padrão.
4. **Conte um defeito que os testes não pegaram.**
   O provedor de um modelo podia ser trocado sem nenhum teste falhar, porque o teste lia a mesma tabela. Descobri
   injetando defeitos de propósito.
5. **O que é esgotamento de conexões?**
   O banco aceita poucas conexões ao mesmo tempo. Se cada uma fica presa em um trabalho lento, os outros pedidos
   param, mesmo com o servidor ocioso.

---

## 7. Para ir além

**O que vem na Fase 2:** RAG. O agente vai responder com base nos documentos que você enviar.

**Para se preparar:**
- Leia sobre *embeddings*: como um texto vira uma lista de números.
- Pense em um documento seu com perguntas cujas respostas você já sabe. Ele será o seu primeiro teste.

**Desafio:** desenhe de memória o diagrama da seção 2.1 e marque onde a chave aparece decifrada. Deve ser em um só
lugar.
