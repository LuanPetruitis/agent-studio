-- Runs once when the database volume is created.
-- pgvector: vector column type + similarity operators (<->, <=>, <#>) used for RAG.
CREATE EXTENSION IF NOT EXISTS vector;
