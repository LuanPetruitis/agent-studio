# Fase 0 · Etapa 06 — Frontend Next.js falando com a API

## 1. Objetivo

Criar a interface do Agent Studio e ligá-la ao backend: uma página que chama o `/health` e mostra o
estado da API, do banco e do pgvector.

**O que você vai aprender:** Server × Client Components, o que é CORS (e o que ele **não** é), como
modelar os estados de uma chamada de rede e como testar um componente.

---

## 2. Conceitos

### 2.1 React, Next.js e App Router

O **React** monta a interface com componentes. O **Next.js** acrescenta rotas, renderização no
servidor e build. No **App Router**, a pasta define a rota: `src/app/page.tsx` é a página `/`, e o
`layout.tsx` é a moldura em volta de todas.

### 2.2 Server × Client Components

| | Server Component (padrão) | Client Component (`"use client"`) |
|---|---|---|
| Onde roda | só no servidor | no servidor (HTML inicial) **e** no navegador |
| Pode usar segredos? | sim | **nunca** |
| `useState`, `useEffect`, cliques | não | sim |
| Envia JavaScript ao navegador | não | sim |

A estratégia é deixar tudo no servidor e marcar como cliente só a parte interativa.

**Hidratação** é quando o React, no navegador, assume o HTML que veio pronto e liga os cliques.

### 2.3 CORS

**Origem** = protocolo + host + porta. Portanto, estas três são diferentes:
`http://localhost:3000`, `http://localhost:8000` e `http://127.0.0.1:3000`.

Por segurança, o navegador não deixa uma página **ler** respostas de outra origem, a menos que o
servidor autorize com um cabeçalho:

```
página em :3000 → GET :8000/health  (Origin: http://localhost:3000)
                ← 200 + Access-Control-Allow-Origin: http://localhost:3000  → o navegador libera
```

**O que o CORS não é:**
- Não é um firewall da API. A requisição chega e é executada; o navegador só esconde a resposta.
- Não vale para `curl` nem para outro servidor.
- Não substitui autenticação.

Para requisições com efeitos, como `DELETE` ou JSON via `POST`, o navegador pergunta antes com um
`OPTIONS`, o **preflight**.

### 2.4 shadcn/ui

Não é uma biblioteca fechada: um comando **copia** o código dos componentes para
`src/components/ui/`. O código passa a ser seu, para ler e alterar. O estilo vem do **Tailwind**,
com classes como `gap-8` e `text-center`.

---

## 3. Passo a passo

### 3.1 Backend: liberar a origem

`app/core/config.py`:
```python
cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:3000"]
```
Para listas, o `pydantic-settings` espera JSON (`["http://..."]`). `NoDecode` desliga isso, e um
validador separa o texto por vírgulas. Ele também remove a barra final: o navegador envia a origem
sem ela, e a comparação é exata.

`app/main.py`:
```python
app.add_middleware(CORSMiddleware, allow_origins=get_settings().cors_origins, allow_methods=["GET"])
```
Um **middleware** envolve todas as rotas. Liberamos só `GET`, o único método em uso; a lista cresce
com as rotas da Fase 1.

**Uma mudança necessária:** `create_app()` agora lê a configuração. Com `app = create_app()` no fim
do arquivo, um simples `import` já exigiria o `DATABASE_URL`. Removemos essa linha, e o Uvicorn chama
a função (`factory=True`). Importar um módulo não deveria ter efeitos colaterais.

### 3.2 Criação do projeto

```bash
npx create-next-app@latest frontend --typescript --tailwind --eslint --app --src-dir
npx shadcn@latest init
npx shadcn@latest add badge card button
```

O `AGENTS.md` gerado avisa ferramentas de IA de que esta versão do Next mudou convenções e aponta
para a documentação em `node_modules/next/dist/docs/`. É um bom exemplo de contexto escrito para
agentes, assim como o nosso `CLAUDE.md`.

### 3.3 `src/lib/api.ts`

```ts
const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
```
O valor é **gravado no JavaScript durante o build**. Mudar a variável depois não tem efeito sem um
novo build, o que vai importar no Docker.

```ts
if (!response.ok && response.status !== 503) throw new Error(...)
```
O `fetch` só dá erro sozinho em falha de rede. Um 500 chega como resposta normal, e verificar é
tarefa nossa. O 503 é aceito porque a API está no ar e explica o que falta.

`cache: "no-store"` evita status antigo, e `AbortSignal.timeout` desiste após 10 segundos.

### 3.4 `src/components/api-status.tsx`

```ts
type State =
  | { kind: "loading" }
  | { kind: "loaded"; health: Health }
  | { kind: "unreachable" };
```
Uma **união discriminada**. Com três variáveis soltas (`loading`, `error`, `data`) seria possível
ter "carregando" e "erro" ao mesmo tempo. Assim, estados impossíveis não existem, e o TypeScript só
deixa ler `health` quando ele está lá.

```ts
useEffect(() => {
  const controller = new AbortController();
  getHealth(controller.signal).then(...).catch(...);
  return () => controller.abort();
}, [attempt]);
```
A função devolvida pelo `useEffect` é a **limpeza**. Ela cancela a chamada antiga quando o
componente sai da tela ou quando começa uma nova tentativa, e evita que uma resposta atrasada
sobrescreva a mais recente.

`aria-live="polite"` faz leitores de tela anunciarem a mudança de status.

### 3.5 `src/app/page.tsx`

É um Server Component: só o `<ApiStatus />` leva JavaScript nosso ao navegador.

### 3.6 Testes

Usamos **Vitest** e **Testing Library**. O teste procura o que a pessoa vê (textos, botões), não
detalhes internos, então continua valendo se o componente for reescrito.

> **Versões:** o Vitest 5 e o jsdom 31 não suportam o Node 25 desta máquina, que não é LTS. Usamos o
> Vitest 4 e o jsdom 27. Diante de um conflito, entender a causa é melhor do que `--force`.

---

## 4. Como testar

Três terminais, a partir da raiz:
```bash
docker compose up -d --wait db
cd backend && uv run python -m app
cd frontend && npm ci && npm run dev
```
Abra http://localhost:3000.

| Cenário | Como provocar | O que aparece |
|---|---|---|
| Tudo certo | — | No ar · Conectado · 1.0.0 |
| Banco parado | `docker compose stop db` e "Verificar de novo" | No ar · Fora do ar · Indisponível |
| API parada | Ctrl+C no backend | "Não foi possível falar com a API" |
| CORS bloqueado | `npm run build && npx next start -p 3001` e abrir a porta 3001 | a mesma mensagem |

No caso do CORS, o console do navegador (F12) mostra:
```
Access to fetch at 'http://localhost:8000/health' from origin 'http://localhost:3001'
has been blocked by CORS policy: No 'Access-Control-Allow-Origin' header is present
```
A página não consegue distinguir "API parada" de "bloqueado por CORS": o navegador esconde o motivo
do código. Só o console conta.

Verificações automáticas:
```bash
npm run lint && npm run typecheck && npm test && npm run build
```

---

## 5. Erros comuns / armadilhas

- **`allow_origins=["*"]` para "resolver" o CORS**: libera qualquer site a ler a API. Liste as origens.
- **Abrir por `127.0.0.1:3000`**: é outra origem. Em desenvolvimento, o próprio Next bloqueia parte
  dos recursos, e a página fica presa em "Verificando…". Use `localhost`.
- **Erro 500 aparecendo como erro de CORS**: uma falha não tratada pode sair sem o cabeçalho. Olhe o
  log do backend antes de mexer no CORS.
- **`"use client"` em tudo**: aumenta o JavaScript enviado e perde as vantagens do servidor.
- **Segredo em Client Component**: vai para o navegador. A chave do LLM ficará só no backend.
- **Tipos duplicados**: `Health` no TypeScript repete o modelo Python, e nada garante que continuem
  iguais. Dá para gerar os tipos a partir do `/openapi.json`; avaliamos quando houver mais rotas.

---

## 6. Perguntas de entrevista

1. **O que é CORS e contra o que ele protege?**
   Um mecanismo do navegador em que o servidor declara quais origens podem ler suas respostas.
   Protege o usuário de sites maliciosos que leriam dados de outros sites em seu nome.
2. **O CORS protege minha API contra acesso indevido?**
   Não. `curl` e servidores o ignoram. Para isso existem autenticação e autorização.
3. **Quando usar um Client Component?**
   Quando há estado, eventos ou APIs do navegador. O resto fica no servidor.
4. **Por que cancelar requisições no `useEffect`?**
   Para evitar condições de corrida, em que uma resposta antiga sobrescreve a nova.
5. **O que acontece com variáveis `NEXT_PUBLIC_*` no build?**
   O valor é embutido no JavaScript. É público e só muda com um novo build.

---

## 7. Para ir além

- CORS na MDN: https://developer.mozilla.org/pt-BR/docs/Web/HTTP/Guides/CORS
- Server e Client Components: https://nextjs.org/docs/app/getting-started/server-and-client-components
- Experimento: com o CORS bloqueado, veja o log do backend. A requisição chegou e foi atendida, o que
  prova que o bloqueio é do navegador.
- Experimento: abra a aba *Network* (F12) e compare os cabeçalhos da resposta nas portas 3000 e 3001.
