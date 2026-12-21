# ADR 001 — pgvector como banco vetorial

- **Status:** aceita
- **Data:** 2026-12-21
- **Fase:** 0 (base), impacta a Fase 2 (RAG)

## Contexto

O RAG (Fase 2) precisa guardar embeddings dos trechos de documentos e buscar os mais parecidos
com a pergunta do usuário. Ao mesmo tempo, o projeto já precisa de um banco relacional para
agentes, versões, conversas, ferramentas e evals.

Requisitos que pesam:
- **Isolamento**: toda busca precisa ser filtrada por `agent_id` (um cliente nunca vê os trechos de outro).
- **Consistência**: excluir um documento precisa excluir seus trechos e vetores junto.
- **Busca híbrida**: combinar similaridade vetorial com busca por palavra-chave (full-text).
- **Simplicidade operacional**: projeto de uma pessoa, deploy barato.

## Opções consideradas

| | pgvector (Postgres) | ChromaDB | Qdrant / Pinecone / Weaviate |
|---|---|---|---|
| Serviços a operar | 1 (o mesmo banco) | 2 | 2 (ou SaaS pago) |
| Transação com dados relacionais | ✅ mesma transação | ❌ | ❌ |
| Filtro por `agent_id` | `WHERE` comum, com índice | metadados | payload/metadados |
| Busca híbrida | vetor + `tsvector` num SQL só | limitada | boa (Qdrant/Weaviate) |
| Escala | milhões de vetores com HNSW | protótipos | dezenas/centenas de milhões |
| Curva de aprendizado | SQL | API Python simples | API própria |

## Decisão

Usar **Postgres + pgvector** (imagem `pgvector/pgvector:pg17`) como banco relacional **e** vetorial.

O código de busca fica atrás de uma interface `VectorStore` (Fase 2), para permitir **comparar**
com ChromaDB/Qdrant depois, nos evals.

## Consequências

- ➕ Um serviço só no Docker Compose e no deploy (Neon/Supabase já oferecem pgvector).
- ➕ Exclusão, isolamento e busca híbrida resolvidos com SQL e transações.
- ➖ Para centenas de milhões de vetores, um banco dedicado escalaria melhor. Fora do escopo deste projeto.
- ➖ Ajuste de índices (HNSW × IVFFlat, `ef_search`) fica por nossa conta; vira conteúdo de estudo na Fase 2.
