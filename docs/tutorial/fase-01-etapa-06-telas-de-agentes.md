# Fase 1 · Etapa 06 — Telas de agentes

## 1. Objetivo

Criar, editar e arquivar agentes pela tela, sem tocar na API.

**O que você vai aprender:** como ligar uma tela às regras do backend, tratar erros por campo, resolver
conflitos de edição e não perder o que a pessoa digitou.

---

## 2. Conceitos

### 2.1 Uma regra, um dono

O nome tem no máximo 120 caracteres. Essa regra poderia estar no backend, na tela ou nos dois.
Repetida, um dia as duas versões divergem.

Aqui o **backend é o dono**. Ele recusa com 422 e diz qual regra falhou; a tela só traduz:

```json
{"type": "string_too_long", "loc": ["body", "config", "tone"], "ctx": {"max_length": 500}}
```
→ "Use no máximo 500 caracteres.", abaixo do campo Tom de voz.

| | Validar só no backend (nosso) | Validar também na tela |
|---|---|---|
| Regras para manter | um lugar | dois |
| Resposta ao usuário | ao enviar | enquanto digita |

### 2.2 Estados de uma tela

Toda tela que busca dados pode estar carregando, com dados, vazia ou com falha. Um tipo com um caso
para cada evita combinações impossíveis, como "carregando" e "falhou" ao mesmo tempo:

```ts
type State =
  | { kind: "loading" }
  | { kind: "loaded"; agents: AgentSummary[] }
  | { kind: "failed" };
```

### 2.3 Conflito de edição

Duas pessoas abrem a versão 2. A primeira salva e cria a 3. A segunda, ao salvar, recebe 409 (Etapa 02).
A tela mantém o que ela digitou e oferece duas saídas:

- **Salvar as minhas por cima:** cria a versão 4. A 3 continua no histórico, então nada se perde.
- **Descartar as minhas e ver a atual.**

---

## 3. Passo a passo

### 3.1 `src/lib/api.ts` e `src/lib/agents.ts`

`request` concentra endereço, JSON, tempo limite e erros. Ele separa dois casos que a tela trata de
forma diferente:

| Erro | Significa |
|---|---|
| `ApiError` | a API respondeu e recusou |
| outro | não houve resposta: rede, CORS ou tempo esgotado |

`describeSaveError` transforma o erro em algo que a tela sabe mostrar: `fields`, `conflict` ou `other`.

### 3.2 `agent-list.tsx`: a lista

Ao trocar entre Ativos e Arquivados, o `AbortController` cancela a busca anterior. Sem isso, uma
resposta atrasada poderia mostrar os arquivados na aba dos ativos.

### 3.3 `agent-form.tsx`: o formulário

O mesmo formulário cria e edita. Ele guarda duas cópias:

```ts
const [saved, setSaved] = useState(initial);  // como está no servidor
const [draft, setDraft] = useState(initial);  // o que está na tela
const changed = !isSame(draft, saved);
```
Da comparação saem o botão desabilitado quando nada mudou e o aviso ao sair.

Depois de salvar, usamos a resposta **do servidor**, que pode ter ajustado algo, como remover espaços
do nome.

### 3.4 Acessibilidade

```tsx
<Input id="tone" aria-invalid={…} aria-describedby="tone-help" />
<p id="tone-help">Use no máximo 500 caracteres.</p>
```
O leitor de tela anuncia o campo e o erro juntos. Ao recusar, o foco vai para o primeiro campo com
problema **na ordem da tela**.

### 3.5 `use-unsaved-warning.ts`: não perder o texto

São dois avisos, porque há dois jeitos de sair:

- fechar ou recarregar a aba dispara `beforeunload`;
- um link interno não recarrega a página, então interceptamos o clique.

O botão voltar do navegador **não está coberto**.

### 3.6 Next.js: a tela escondida

Com `cacheComponents`, ao navegar o Next **esconde** a tela anterior, com o estado, em vez de
destruí-la. É bom para voltar rápido, mas "Novo agente" reabriria preenchido com o agente recém-criado.
A saída é trocar a `key` depois de criar: para o React, uma `key` nova é outro formulário.

A página `/agents/[id]` precisa de `<Suspense>`, porque o id só existe quando alguém abre a página.

> A Etapa 07 achou mais dois efeitos dessas telas escondidas e corrigiu os dois. Veja a seção 3.6 de lá.

---

## 4. Como testar

```bash
make check-frontend
```
Esperado: todos os testes passando (31 no fim desta etapa), lint, tipos e build.

Na tela, com `make up`, abra <http://localhost:3000>:

1. Clique em "Novo agente" e envie vazio: os erros aparecem nos campos.
2. Crie um agente e mude o tom: a versão vai para 2.
3. **Conflito:** abra o mesmo agente em duas abas, salve em uma e depois na outra.
4. Mude algo e clique em "Agent Studio": a tela pergunta antes de sair.

Quinze defeitos injetados: catorze pegos. O décimo quinto era uma linha sem efeito, que foi removida.

---

## 5. Erros comuns / armadilhas

- **Limpar o formulário quando dá erro.** A pessoa perde o que escreveu.
- **Mostrar só "Erro 422".** Diga qual campo e como corrigir.
- **Resolver o conflito sem avisar.** Salvar por cima só quando a pessoa pede.
- **`maxLength` no campo.** Ele corta em silêncio um texto colado, sem a pessoa notar.
- **Tipos copiados à mão.** Os de `agents.ts` espelham o backend. Se um mudar, o TypeScript não avisa.

---

## 6. Perguntas de entrevista

**1. Onde você valida os dados?**
Sempre no backend, porque a tela pode ser contornada. Na tela, quando a resposta imediata compensa
manter a regra em dois lugares.

**2. O que mostrar quando duas pessoas editam o mesmo registro?**
O conflito, sem perder o texto de ninguém: sobrescrever de forma consciente ou carregar a versão atual.

**3. O que é uma condição de corrida em uma tela?**
Duas buscas em andamento, e a mais antiga chega por último e substitui a certa. Cancelo a anterior ou
ignoro a resposta dela.

**4. Para que serve a `key` no React, além de listas?**
Ela identifica o componente. Trocar a `key` descarta o estado e começa do zero.

---

## 7. Para ir além

- Gere os tipos do frontend a partir de <http://localhost:8000/openapi.json>, com `openapi-typescript`,
  e compare com os escritos à mão.
- Navegue pelo formulário só com o teclado.
- Pesquise como avisar antes de sair pelo botão voltar.
