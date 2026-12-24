# DRONA — Subject Content Availability Probe (Read-Only)

- **Date:** 2026-08-29
- **Author:** Aegis (HULK PM) — read-only investigation, PO point A only
- **Scope:** Determine what subject content actually exists in the current Vector DB / storage of the DRONA (merged) production repository.
- **Method:** Repository/code inspection + read-only SQLite/Chroma queries. **No writes, no reindex, no config change.**

---

## CONFIRMED FACTS

### Vector store / database
- **Store:** ChromaDB (persistent, local, disk-backed).
  - Primary store: `vector_db/chroma.sqlite3` + HNSW index dirs under `vector_db/`.
  - Secondary (abandoned/empty): `vector_db_bad/chroma.sqlite3` — **0 embeddings**.
  - Staging copy: `data/class10/biology/textbook/staging/DOC000013/vectordb/chroma.sqlite3` (collection `knowledge`, 51 embeddings — mirror of the DOC000013 build).
- **Active collection:** `icse_class10` (id `1db78f7b-e0d0-425d-856f-213b88c5f7c1`).
- **Embedding model:** `all-MiniLM-L6-v2` → **384-dim** vectors (confirmed via collection `dimension=384`).
- **Index:** HNSW (local-persisted) vector segment + SQLite metadata segment.

### Collection content (read-only count)
- **Total embeddings in `icse_class10`: 51** (verified in `embeddings` table and `max_seq_id=51`).
- **Subject distribution: 100% Biology (51/51).**
- **source_type distribution: 100% textbook (51/51).**
- **Distinct documents: exactly 1 — `DOC000013`** (Biology textbook).
- All 51 chunks carry identical board=ICSE, grade=10 (metadata field values).

### Subject metadata — EXISTS in schema and is populated
- Collection schema keys (`schema_str`): `document_id`, `board`, `source_type`, `grade`, `subject`, `heading` (plus `chroma:document`).
- Metadata rows: 357 rows = 51 embeddings × 7 keys.
- `subject` field is populated but the **only value present is "Biology"**.

### Retrieval wiring (production)
- `src/retrieval/knowledge_provider.py` → `get_collection()` returns `icse_class10` at `./vector_db`. **This is what `src/batman_engine.py` uses at module load (line 151).**
- `src/retrieval/vector_retriever.py` → also `icse_class10` at `VECTOR_DB_DIR`.
- `src/retrieval/retrieval_engine.py` → `collection.query(query_embeddings=[...], n_results=top_k)` with **no `where=` / metadata filter**.

### Source material on disk (registered, but NOT indexed)
- `data/document_registry.json` — **75 documents registered**:
  - Physics **41** (textbook 13, samplesolvedpapers 11, pyq 17)
  - Biology **23** (textbook 18, samplesolvedpapers 5)
  - Chemistry **11** (textbook 11)
  - **Maths 0**
- Subject folders exist under `data/class10/`: `physics/`, `chemistry/`, `maths/`, `biology/`, `curriculum/`.
- Embeddings on disk (`.npy`): **only** `data/class10/biology/textbook/staging/DOC000013/embeddings.npy`. No `.npy` for Physics, Chemistry, Maths, or any other Biology document.
- Maths folder is effectively empty: only `maths/notes/source/metadata.json` and `maths/pyq/source/metadata.json` (skeleton metadata, no content, no registry entries).

---

## UNKNOWN / NOT VERIFIABLE (read-only constraint)

- Whether the 51 Biology chunks are a "correct/complete" chunking of DOC000013 (no QA of chunk quality performed — out of scope).
- Whether a separate/remote vector store (e.g. Supabase) holds any subject data: `src/config/storage.json` says `backend: supabase`, but **no live credentials/config for a vector store were exercised**. The only reachable vector store is the local Chroma at `vector_db/`. (A Supabase backend may exist for app storage, not for vectors.)
- Whether DOC000013's Biology textbook is the *current/final* production curriculum document for Biology.
- Full per-chunk heading/chunk-size statistics (not collected; count-only probe).

---

## SUBJECT-WISE CONTENT STATUS

| Subject | Registry docs | Embeddings on disk | In active Vector DB (`icse_class10`) | Verdict |
|---|---|---|---|---|
| **Physics** | 41 (textbook 13, sqp 11, pyq 17) | 0 `.npy` | **0 chunks** | ❌ Not indexed |
| **Chemistry** | 11 (textbook 11) | 0 `.npy` | **0 chunks** | ❌ Not indexed |
| **Maths** | 0 | 0 `.npy` | **0 chunks** | ❌ No content (folder skeleton only) |
| **Biology** | 23 (textbook 18, sqp 5) | 1 doc only (DOC000013) | **51 chunks (1 doc)** | ⚠️ Partially indexed (1/23 docs) |

**Bottom line: the production Vector DB contains Biology-only content — 51 chunks from a single Biology textbook document (DOC000013). Physics, Chemistry, and Maths have registered/on-disk source material but nothing is embedded or queryable.**

---

## RETRIEVAL / SUBJECT-METADATA STATUS

- **Metadata identifying subject:** ✅ exists — `subject` metadata key is part of the collection schema and is populated on every chunk.
- **Ability to filter/retrieve by subject today:** ❌ **No.** The retrieval layer (`retrieval_engine.py`, `vector_retriever.py`, `knowledge_provider.py`) issues unfiltered `collection.query(...)` calls — no `where=` predicate is passed anywhere in `src/retrieval/` or `src/ingestion/`.
- **Implication:** Even if multi-subject data were added to the store, the current retrieval path would query across all of it with no subject gating. Subject is currently used only at the *prompt/instruction* level in `src/batman_engine.py` (e.g. `build_subject_followup_instruction`), not at the *vector retrieval* level.
- Subject-aware retrieval would be structurally **possible** (Chroma supports `where={"subject": ...}` and the field is indexed per `schema_str`), but it is **not wired up**.
- **Note (out of scope, observed only):** Subject-specific prompt/guard is **not** proposed or implemented here, per PO instruction — discovery only.

---

## CONCLUSION

1. **The current DRONA Vector DB is Biology-only.** The single active Chroma collection `icse_class10` holds 51 chunks, all from Biology textbook `DOC000013`.
2. **Physics and Chemistry have real source material on disk and in the document registry (41 and 11 docs respectively) but are entirely absent from the vector store** — no embeddings exist for them.
3. **Maths has essentially no content** — only an empty folder skeleton (2 `metadata.json` files), zero registry entries, zero embeddings.
4. **Subject metadata exists and is well-formed** (schema + populated `subject` key), so subject-tagged retrieval is feasible, **but the retrieval layer currently performs no subject filtering** (no `where=` usage).
5. **Consequence for any subject-aware requirement:** retrieval today is globally scoped to one Biology textbook. Subject-scoped behavior (for Chemistry, Maths, or per-subject gating) would require an **indexing build** for the missing subjects (a change to the vector DB — explicitly **out of scope** for this read-only probe) plus wiring a `where=` subject filter into the retrieval layer.

**Recommendation (for later PO decision, not implemented):** treat the current store as "single-subject (Biology) reference content" and do not assume cross-subject availability until the missing subjects are ingested. Flag to the Product Owner that any "subject-wise" feature cannot be satisfied by the current data alone.

---

*Probe performed read-only. No source code, configuration, secrets, or Vector DB data were modified.*
