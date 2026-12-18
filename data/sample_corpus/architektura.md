---
system: Atlas
doc_type: architecture
doc_date: 2024-01-15
---
# Architektura

Atlas składa się z API, workera i bazy Postgres.

## Ruch

Ruch zewnętrzny wchodzi wyłącznie przez API.

## Worker

Worker czyta kolejkę `jobs`.
