# Fase 1.5 · Etapa 03 — Telas de login

## 1. Objetivo

Entrar, criar conta e sair pela tela, sem perder o que estava sendo digitado quando a sessão termina.

**O que você vai aprender:** onde colocar a "porta" de um app, o que fazer quando a sessão acaba no meio do
uso e por que sair deve recarregar a página.

---

## 2. Conceitos

### 2.1 A tela não protege nada

Esconder o app de quem não entrou é **conforto**, não segurança. Quem protege é a API (Etapa 02). A tela só
evita mostrar uma lista vazia com erro.

### 2.2 Três respostas para "quem é você?"

| Resposta | O que mostrar |
|---|---|
| a API diz quem é | o app |
| a API diz que não há sessão | a tela de entrar |
| a API não responde | um aviso, com o status do sistema |

Tratar a terceira como a segunda pediria a senha a alguém que já está conectado.

---

## 3. Passo a passo

### 3.1 `AuthGate`: a porta

Ele envolve o app inteiro, no `layout.tsx`, e pergunta à API quem está usando. Não há página `/login`: a
tela de entrar aparece **no lugar** do conteúdo, e o endereço não muda. Depois de entrar, você já está onde
queria.

### 3.2 A sessão que termina no meio

A sessão dura 30 dias ou até alguém sair. Se ela acaba enquanto você escreve um prompt longo, mandar para o
login apagaria tudo. Por isso:

```tsx
<div className={state.expired ? "hidden" : "contents"}>{children}</div>
```
O app fica **escondido, não removido**. Você entra de novo e o texto está lá.

Quem avisa é `toApiError`, por onde passa toda recusa da API, inclusive a do chat.

### 3.3 Se entrar outra pessoa

Naquela memória estão os dados de quem saiu. Se o usuário for diferente, a página recarrega do zero. **Sair**
faz o mesmo: o Next.js guarda as telas anteriores, e uma simples troca de tela as deixaria lá.

### 3.4 O formulário

- `autoComplete="current-password"` ao entrar e `"new-password"` ao criar: o gerenciador de senhas sabe se
  preenche ou sugere uma nova.
- As regras continuam só no backend. A tradução dos erros foi para `lib/validation.ts` e serve também ao
  formulário de agentes.
- "E-mail ou senha incorretos" não diz qual dos dois.

---

## 4. Como testar

```bash
make check
```
Esperado: **189 testes no backend** e **115 no frontend**.

Na tela, em <http://localhost:3000>:

1. Crie sua conta. **A primeira fica com os agentes que já existiam.**
2. Em uma janela anônima, crie outra: ela começa vazia.
3. Copie o endereço de um agente da primeira e abra na segunda: "Agente não encontrado".

Dez defeitos injetados, todos pegos.

No navegador, um defeito que os testes não veem: com o botão de sair, o menu do celular passou da largura da
tela. Os testes rodam sem desenhar a página, então **medir a largura faz parte da verificação**.

---

## 5. Erros comuns / armadilhas

- **Redirecionar para `/login` e esquecer de onde a pessoa veio.**
- **Limpar o e-mail quando a senha está errada.**
- **Dizer que saiu sem o servidor confirmar.** A sessão continuaria valendo.
- **Esquecer `credentials: "include"`.** Entre portas diferentes, o cookie não vai sozinho.
- **Duas abas com contas diferentes.** O cookie é um só por navegador: a aba antiga mostra o nome anterior
  até recarregar, e a API responde como a conta nova.

---

## 6. Perguntas de entrevista

**1. Proteger rotas no frontend é segurança?**
Não. É experiência. A autorização está na API, que pode ser chamada sem a tela.

**2. O que fazer quando a sessão expira durante o uso?**
Pedir o login por cima, preservando o estado, e retomar. Se for outra pessoa, recomeçar do zero.

**3. Por que recarregar a página ao sair?**
Para apagar da memória os dados carregados, inclusive os que o roteador guarda.

---

## 7. Para ir além

- Teste com um gerenciador de senhas e veja o efeito do `autoComplete`.
- Pesquise como avisar as outras abas ao sair, com `BroadcastChannel`.
- Pense em como mostrar e encerrar as sessões abertas em outros aparelhos.
