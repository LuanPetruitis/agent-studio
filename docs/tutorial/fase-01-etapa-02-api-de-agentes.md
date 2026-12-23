# Fase 1 · Etapa 02 — API de agentes

## 1. Objetivo

Criar as rotas para cadastrar, listar, editar e arquivar agentes, em que cada edição da configuração
gera uma versão nova.

**O que você vai aprender:** desenho de rotas REST, validação com Pydantic, separação em camadas,
edições simultâneas e isolamento entre clientes.

---

## 2. Conceitos

### 2.1 As rotas

| Método e rota | O que faz | Sucesso |
|---|---|---|
| `POST /agents` | Cria o agente com a versão 1 | 201 |
| `GET /agents` | Lista os ativos (`?archived=true` lista os arquivados) | 200 |
| `GET /agents/{id}` | Mostra o agente e a versão atual | 200 |
| `PUT /agents/{id}` | Salva a edição | 200 |
| `POST /agents/{id}/archive` e `/unarchive` | Arquiva e restaura | 200 |
| `GET /agents/{id}/versions` | Histórico, da mais nova para a mais antiga | 200 |

Não existe `DELETE`: arquivar preserva o histórico.

**Por que `PUT` e não `PATCH`?** `PUT` substitui tudo; `PATCH` altera só o que veio. A tela carrega o
formulário inteiro e devolve o formulário inteiro, então `PUT` descreve melhor o que acontece.

### 2.2 Três camadas

```
app/api/agents.py       HTTP: rota, código de status, formato da resposta
app/services/agents.py  Regras: versões, slug, conflitos
app/models/             Tabelas
```

O serviço não sabe que HTTP existe. Quando um agente não é encontrado, ele lança
`AgentNotFoundError`, e só `app/api/errors.py` traduz isso para 404. Assim, a mesma regra servirá a
tarefas em segundo plano (Fase 2) e aos evals (Fase 4).

Os **schemas** (`app/schemas/`) são o contrato da API e ficam separados dos modelos do banco. Se a
API devolvesse a tabela direto, uma coluna interna nova vazaria para fora sem ninguém perceber.

### 2.3 O problema da atualização perdida

```
Ana abre a versão 1 ─────────────── Ana salva tom "Formal"
    Bia abre a versão 1 ─────────────────── Bia salva tom "Divertido"
```

Sem proteção, Bia apaga a mudança da Ana sem saber. São necessárias **duas** defesas:

| | O que resolve | Como |
|---|---|---|
| **Controle otimista** | Minutos entre abrir e salvar | A edição informa `base_version`. Se não é mais a atual, a resposta é **409 Conflict** |
| **Trava no banco** | Milissegundos entre ler e gravar | `SELECT ... FOR UPDATE` faz a segunda requisição esperar a primeira |

Só a primeira não basta: duas requisições no mesmo instante leriam "versão 1" e ambas passariam na
verificação.

O nome *otimista* vem de apostar que conflitos são raros: ninguém é impedido de abrir a tela, e a
verificação só acontece ao salvar.

### 2.4 Isolamento desde já

Toda consulta filtra por `workspace_id`, mesmo havendo um só workspace. Um agente de outro workspace
responde **404**, e não 403, porque 403 confirmaria que ele existe.

---

## 3. Passo a passo

### 3.1 Migration `0003`: workspace padrão

Insere o workspace único, com um id fixo. O `downgrade` só o remove se estiver vazio, porque desfazer
uma migration não deve apagar os agentes de ninguém.

### 3.2 `app/core/workspace.py`

```python
def get_workspace_id() -> UUID:
    return DEFAULT_WORKSPACE_ID
```
É o único lugar que sabe que não há login. Quando houver, só esta função muda.

### 3.3 `app/schemas/agent.py`

```python
model_config = ConfigDict(extra="forbid", from_attributes=True)
```
- `extra="forbid"`: um campo com erro de digitação vira erro 422, em vez de ser ignorado.
- `from_attributes=True`: permite montar o schema a partir de uma linha do banco.

**Criação e edição têm regras diferentes.** `NewAgentConfig` tem valores padrão; `AgentConfig`, usado
na edição, não tem. Se tivesse, esquecer o campo `tone` numa edição apagaria o tom em silêncio.

```python
Name = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=120),
    AfterValidator(reject_null_character),
]
```
- A **ordem** importa. Na primeira tentativa, o tamanho era medido antes de cortar os espaços, e um
  nome vazio (`" "`) era aceito. Um teste pegou.
- O caractere nulo (`\x00`) é válido em JSON, mas o Postgres não o armazena. Sem a checagem, o usuário
  receberia um erro 500.

### 3.4 `app/services/agents.py`

**Slug.** `slugify` transforma "Atenção ao Cliente!" em `atencao-ao-cliente`. Se já existir, vira
`atencao-ao-cliente-2`. A criação trava a linha do workspace, então duas criações simultâneas não
escolhem o mesmo. Renomear o agente **não** muda o slug, para não quebrar links.

**Edição.**

```python
agent, version = await get_agent(session, workspace_id, agent_id, lock=True)
if version.number != data.base_version:
    raise VersionConflictError(current=version.number)
```
A trava vem **antes** da verificação e dura até o `commit`.

```python
if data.config != AgentConfig.model_validate(version):
```
Só cria versão se a configuração mudou. Trocar o nome não muda o comportamento.

**Por que duas consultas em `get_agent`?** Um `JOIN` com `FOR UPDATE` parece mais eficiente, mas
esconde uma armadilha. Depois de esperar a trava, o Postgres relê o agente, que agora aponta para a
versão 2, mas ainda compara com a versão 1 lida antes. O par não casa, e o resultado vem **vazio**: o
usuário receberia 404 no lugar de 409.

### 3.5 `app/main.py`

O CORS passa a aceitar `POST`, `PUT` e o cabeçalho `Content-Type`. Sem isso, o navegador bloquearia
as telas da Etapa 06, embora o `curl` funcionasse.

---

## 4. Como testar

```bash
make check-backend
```
Esperado: **76 testes passando**.

Para experimentar, suba o projeto e abra <http://localhost:8000/docs>, uma tela gerada pelo FastAPI
a partir dos schemas:

```bash
make up
```

```bash
curl -s http://localhost:8000/agents -H 'Content-Type: application/json' -d '{"name":"Atenção ao Cliente","config":{"system_prompt":"Você atende clientes de uma loja."}}'
```

Depois, no `/docs`, edite o agente duas vezes com `base_version: 1`. A segunda deve responder 409.

Seis defeitos injetados de propósito, todos pegos:

| Defeito | Testes que falharam |
|---|---|
| Editar sem trava | edições simultâneas |
| Criar sem trava | criações simultâneas |
| Sem filtro de workspace ao buscar | 5 testes de isolamento |
| Sem filtro de workspace ao listar | 5 testes de isolamento |
| Sem verificar `base_version` | edição antiga e edições simultâneas |
| Criar versão sempre | renomear |

---

## 5. Erros comuns / armadilhas

- **Verificar e depois gravar, sem trava.** Funciona em todos os testes manuais e falha em produção.
- **Valor padrão em `PUT`.** Um campo esquecido é apagado em silêncio.
- **Esquecer o filtro de workspace numa rota nova.** O teste de isolamento percorre uma lista de rotas:
  acrescente a nova rota nela.
- **Achar que `base_version` protege tudo.** Trocar só o nome não cria versão, então duas trocas de
  nome simultâneas não geram conflito: vale a última.
- **Lista sem paginação.** Serve para dezenas de agentes. Com milhares, será preciso paginar.

---

## 6. Perguntas de entrevista

**1. Qual a diferença entre controle otimista e pessimista?**
O pessimista trava o registro enquanto alguém edita. O otimista deixa todos editarem e verifica ao
salvar. O otimista é melhor quando a edição demora e conflitos são raros.

**2. O que `SELECT ... FOR UPDATE` faz?**
Trava as linhas lidas até o fim da transação. Outra transação que queira alterá-las ou travá-las
espera. Leituras comuns continuam funcionando.

**3. Quando responder 409, 422 e 404?**
409: o pedido é válido, mas conflita com o estado atual. 422: os dados são inválidos. 404: o recurso
não existe ou o usuário não pode saber que existe.

**4. Por que separar schema da API e modelo do banco?**
Para evoluir cada um no seu ritmo e não expor colunas internas por acidente.

**5. Como testar uma condição de corrida?**
Disparando requisições ao mesmo tempo contra um banco real e verificando a regra final, por exemplo
"exatamente uma vence". Depois, remova a trava e confirme que o teste falha.

---

## 7. Para ir além

- Abra dois terminais com `psql`, faça `BEGIN; SELECT ... FOR UPDATE` no primeiro e tente alterar a
  mesma linha no segundo. Veja-o esperar.
- Leia sobre [travas explícitas no Postgres](https://www.postgresql.org/docs/17/explicit-locking.html).
- Pesquise os cabeçalhos HTTP `ETag` e `If-Match`: fazem o mesmo papel do `base_version`.
