# Fase 1 · Etapa 01 — Tabelas do agente

## 1. Objetivo

Criar as tabelas `workspaces`, `agents` e `agent_versions`, com as regras garantidas pelo próprio
banco.

**O que você vai aprender:** por que versionar prompts, como modelar algo imutável, chaves
estrangeiras compostas e adiadas, e por que uma migration gerada precisa ser revisada.

---

## 2. Conceitos

### 2.1 Um prompt é código

Mudar uma frase do prompt muda o comportamento do agente. Se a edição apaga o texto antigo, ninguém
consegue explicar a resposta ruim de ontem nem provar que a mudança de hoje melhorou algo.

A solução é a mesma do git: cada mudança cria uma **versão** nova, e as antigas nunca são alteradas.

```
workspaces 1 ──── N agents 1 ──── N agent_versions
                      │                    ▲
                      └─ current_version_id┘
```

| Tabela | Guarda | Muda? |
|---|---|---|
| `workspaces` | O dono de tudo | raramente |
| `agents` | Identidade: nome, endereço (`slug`), arquivado ou não | sim |
| `agent_versions` | Comportamento: persona, prompt, modelo, effort, limite de tokens | **nunca** |

**Como decidir onde fica um campo?** Pergunte: "isto muda a resposta do agente?". Se sim, vai para a
versão.

A escolha está registrada na [ADR 002](../decisoes/002-versoes-imutaveis-do-agente.md).

### 2.2 Regras no banco ou na API?

Nas duas, com papéis diferentes:

| | API (Pydantic) | Banco (constraints) |
|---|---|---|
| Papel | Mensagem de erro clara para o usuário | Última garantia |
| Pega scripts e SQL manual? | não | sim |
| Pega duas requisições simultâneas? | não | sim |

O caso das requisições simultâneas é o mais importante. A API pode consultar "este slug existe?",
receber "não" duas vezes ao mesmo tempo e gravar dois iguais. Só a restrição `UNIQUE` impede.

### 2.3 Chave estrangeira composta

Uma chave simples em `current_version_id` garantiria apenas que a versão **existe**. O agente A
poderia apontar para a versão do agente B e responder com o prompt de outro cliente.

A chave composta exige que o par exista junto:

```
(agents.id, agents.current_version_id) → (agent_versions.agent_id, agent_versions.id)
```

### 2.4 Chave adiada (*deferred*)

O agente precisa de uma versão, e a versão precisa de um agente. Quem nasce primeiro?

Normalmente o Postgres verifica a chave a cada comando, e o primeiro `INSERT` falharia. Com
`DEFERRABLE INITIALLY DEFERRED`, ele verifica só no **commit**. Dentro da transação a ordem não
importa; no fim, tudo precisa estar consistente.

A alternativa seria aceitar `current_version_id` vazio. Funcionaria, mas todo código que lê um agente
teria de tratar o caso "agente sem versão", que nunca deveria existir.

---

## 3. Passo a passo

### 3.1 `app/models/workspace.py`

```python
id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
```
- `Mapped[UUID]` define o tipo para o mypy e para o banco ao mesmo tempo.
- Um **UUID** não revela quantos registros existem e não pode ser adivinhado por sequência, como
  `/agents/1`, `/agents/2`. Ele **não** substitui a checagem de permissão.
- O id nasce no Python, então o conhecemos antes de gravar. Isso resolve a referência circular.

```python
created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
```
O relógio usado é o do banco, um só para todos os processos, e sempre com fuso horário.

Não há login ainda: usaremos um workspace único. A coluna `workspace_id` já existe para o login
entrar depois sem refazer as tabelas.

### 3.2 `app/models/agent.py`: `Agent`

- `UniqueConstraint("workspace_id", "slug")`: dois workspaces podem ter um agente `suporte`, mas o
  mesmo workspace não. Essa restrição também cria um índice, que serve para listar os agentes de um
  workspace.
- `CheckConstraint` do slug: só letras minúsculas, números e hífens, porque ele vai aparecer em URLs.
- `archived_at`: vazio significa ativo. Uma data diz mais que um `true`, porque conta *quando*.
- `use_alter=True`: avisa ao SQLAlchemy que esta chave fecha um ciclo e deve ser criada depois.

### 3.3 `app/models/agent.py`: `AgentVersion`

- `UniqueConstraint("agent_id", "number")`: impede duas "versão 3" no mesmo agente.
- `UniqueConstraint("agent_id", "id")`: parece redundante, já que `id` é único. Existe porque o
  Postgres exige uma restrição única exatamente nas colunas apontadas pela chave composta.
- `effort` tem uma lista fechada de valores. `model` não tem: modelos novos surgem com frequência, e
  cada um exigiria uma migration. A API valida.
- `ondelete="CASCADE"`: apagar um agente apaga suas versões.

### 3.4 A migration `0002`

O comando usual gera o arquivo comparando os modelos com o banco:

```bash
make migration m="create agent tables"
```

**A revisão encontrou um erro.** O Alembic escreveu a chave circular dentro do `create_table`, com
`use_alter=True`. Nesse lugar ela é ignorada em silêncio: a migration roda sem erro e o banco fica
**sem a chave**. Movemos para um comando próprio, depois que as duas tabelas existem:

```python
op.create_foreign_key(
    "fk_agents_current_version", "agents", "agent_versions",
    ["id", "current_version_id"], ["agent_id", "id"],
    deferrable=True, initially="DEFERRED",
)
```

O `downgrade` também mudou: a chave precisa sair antes das tabelas.

### 3.5 O gatilho que torna a versão imutável

```sql
CREATE TRIGGER agent_versions_immutable
BEFORE UPDATE ON agent_versions
FOR EACH ROW EXECUTE FUNCTION reject_agent_version_update()
```

Antes de qualquer `UPDATE`, o Postgres chama a função, que lança um erro. O `DELETE` continua
permitido para que apagar um agente funcione.

---

## 4. Como testar

```bash
make check-backend
```
Esperado: **38 testes passando**, 16 deles novos.

Para aplicar no banco de desenvolvimento e ver as tabelas:

```bash
make migrate
```

```bash
docker exec agent-studio-db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "\d agents"'
```

Também provocamos defeitos na migration para avaliar os testes:

| Defeito | Quem pegou |
|---|---|
| Chave circular ausente (o erro real do Alembic) | teste de divergência da Fase 0 |
| Gatilho que não lança erro | `test_version_cannot_be_updated` |
| Chave não adiada | 11 testes |
| `effort` aceitando qualquer texto | **só** o teste específico |

---

## 5. Erros comuns / armadilhas

- **Confiar na migration gerada.** Ela é um rascunho. Leia antes de aplicar.
- **Achar que o teste de divergência vê tudo.** Aqui, ele não notou a mudança num `CHECK`, e gatilhos
  estão fora do alcance dele. Essas regras precisam de testes próprios.
- **Esperar o erro na hora errada.** Com chave adiada, o erro surge no `commit`, não no `flush`. O
  tratamento de erro da API precisa envolver o `commit`.
- **Preencher coluna nova em versões antigas.** Um `UPDATE` numa migration futura vai bater no
  gatilho. Use um valor padrão ao criar a coluna.
- **Esquecer de importar o modelo** em `app/models/__init__.py`. O Alembic não o enxerga.

---

## 6. Perguntas de entrevista

**1. Por que versionar prompts?**
Porque o prompt determina o comportamento. Sem versões, não dá para reproduzir uma resposta, comparar
mudanças em evals nem voltar atrás com segurança.

**2. Por que validar no banco se a API já valida?**
A API não protege contra condições de corrida, scripts e acesso direto. A validação da API serve à
experiência do usuário; a do banco, à integridade.

**3. O que é uma restrição `DEFERRABLE` e quando usar?**
É uma restrição que pode ser verificada no fim da transação em vez de a cada comando. Serve para
referências circulares e para reordenar posições únicas.

**4. Como garantir que um registro aponte para um filho dele mesmo?**
Com uma chave estrangeira composta que inclui o id do pai.

**5. Arquivar ou apagar?**
Arquivar preserva o histórico e permite desfazer. Apagar é necessário quando há obrigação legal, como
um pedido de exclusão de dados pessoais pela LGPD.

---

## 7. Para ir além

- Abra o `psql`, crie um agente dentro de um `BEGIN` sem criar a versão e veja o erro só no `COMMIT`.
- Leia sobre [restrições no Postgres](https://www.postgresql.org/docs/17/ddl-constraints.html).
- Pesquise **UUIDv7**: ele começa pelo horário e melhora a escrita em índices grandes. Por que isso
  ainda não importa aqui?
- Pense: se quiséssemos "rascunho" e "publicado", o que mudaria? Dica: um segundo ponteiro.
