# AD-04: Hybrid retrieval (Postgres / SQLite)

- **Status:** Accepted
- **Source:** Spec Section 6.4 (AD-04)

## Decision
Retrieval = Postgres hybrid (tsvector + pgvector) when available; in-memory hybrid on SQLite. Embeddings run locally.
