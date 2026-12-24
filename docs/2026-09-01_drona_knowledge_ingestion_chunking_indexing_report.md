# DRONA — Knowledge Ingestion / Chunking / Indexing Reconstruction (Read-Only)

- **Date:** 2026-09-01
- **Author:** Aegis (HULK PM) — read-only reconstruction per WP-ingestion--main.md
- **Repository:** `/media/amit/Phoebus/batman_student`
- **Scope:** Reconstruct the ACTUAL current knowledge pipeline: source → extraction → staging → chunking → embeddings → Chroma indexing → retrieval.
- **Method:** Targeted repository/code inspection + read-only Chroma/sqlite verification. **No writes, no reindex, no config change.**
- **Status:** COMPLETE (reconstruction only; no changes proposed).

---

## 1. Executive Summary

DRONA's live knowledge pipeline is **multi-stage and partially parallel**. The active index is a single ChromaDB collection **`icse_class10`** (384-dim, 51 embeddings) backed by **`vector_db/`**, populated exclusively from **one document: `DOC000013` (Biology textbook, The Nervous System)** via `src/ingestion/create_vector_db.py`.

The pipeline path that produced the live index:

```
source PDF → Docling extraction → staging (document.md / document.json / figures/)
          → semantic chunk_builder → chunks.json
          → SentenceTransformer all-MiniLM-L6-v2 → embeddings
          → ChromaDB icse_class10 (vector_db/) via create_vector_db.py
```

Chunking is **semantic / section-header-driven** (`src/ingestion/chunk_builder.py`), NOT character-count based. A **legacy character-count chunker** (`chunk_text.py`, size=1000, overlap=200) and a **second embedding/index path** (`src/embedding/`) targeting a **`knowledge`** collection in a document-staging vectordb both still exist and constitute parallel/legacy paths.

The `document_registry.json` holds **75 documents** (Physics 41, Biology 23, Chemistry 11, Maths 0). All but one are in status `OCR_DONE` (never run through the current Docling extractor to completion); only `DOC000013` is `INDEXED`.

Retrieval is split: production DRONA (`src/batman_engine.py`) and the reusable service (`src/retrieval/vector_retriever.py`) query **`icse_class10`**; the legacy CLI (`src/student_tutor.py`) and the "validated" `retrieval_engine.retrieve()` query the **`knowledge`** collection in the DOC000013 staging vectordb. **No retrieval path applies a subject / metadata `where=` filter.**

All findings were cross-checked against `docs/main.md` (HCA repository research document) and the prior read-only probe `docs/engineering/2026-08-29_drona_subject_content_probe.md`; no discrepancy was found (see §14).

---

## 2. Actual End-to-End Pipeline

| Stage | Implementation (file) | Function / class | Output |
|-------|----------------------|------------------|--------|
| 1. Discovery / registration | `src/ingestion/document_scanner.py` | scan `data/`, writes `data/document_registry.json` + `source/metadata.json` | `document_registry.json` (75 docs) |
| 2. Extraction (Docling) | `src/ingestion/docling_extractor.py` | `DocumentConverter` loop over selected docs | `staging/<DOCID>/document.md`, `document.json`, `figures/*.png`, `figure_manifest.json` |
| 3. Extraction (legacy OCR) | `src/ingestion/pdf_to_text.py`, `ocr_test.py`, `clean_text.py` | pypdf / pytesseract | text extraction (legacy; registry statuses `OCR_DONE`) |
| 4. Staging artifacts | `src/knowledge/knowledge_asset_builder.py` (CPS-006.3A), `src/knowledge/document_adapter.py` | normalize Docling objects | `document.json` normalized access |
| 5. Chunking (semantic, ACTIVE) | `src/ingestion/chunk_builder.py` | `create_chunk()`; section-header split | `chunks.json` |
| 6. Chunking (legacy) | `src/ingestion/chunk_text.py` | `chunk_text()` (1000/200) | character chunks (not used by live index) |
| 7. Embedding (index-time, ACTIVE) | `src/ingestion/create_vector_db.py` | `model.encode(chunk["content"])` | 384-dim vectors into Chroma |
| 8. Embedding (artifact paths) | `src/ingestion/embedding_builder.py`, `src/embedding/embedding_builder.py` | `SentenceTransformer("all-MiniLM-L6-v2")` | `embeddings.json` / `embeddings.npy` |
| 9. Chroma indexing (ACTIVE) | `src/ingestion/create_vector_db.py` | `collection.add(...)` | `icse_class10` @ `vector_db/` |
| 10. Chroma indexing (parallel/legacy) | `src/embedding/vector_db_builder.py` | `collection.add(...)` | `knowledge` @ `DOC000013/vectordb/` |
| 11. Retrieval (production) | `src/retrieval/knowledge_provider.py` → `get_collection()` | used by `src/batman_engine.py` | query `icse_class10` |
| 12. Retrieval (service) | `src/retrieval/vector_retriever.py` | `retrieve_context(question, top_k=3)` | query `icse_class10` |
| 13. Retrieval (legacy CLI) | `src/retrieval/retrieval_engine.py` | `retrieve(question, top_k=5)` | query `knowledge` @ staging vectordb |

---

## 3. Source → Extraction

**Source material layout:** `data/Board/icse/class10/<subject>/<source_type>/source/*.pdf`.

**Registration:** `src/ingestion/document_scanner.py` discovers PDFs, assigns `DOC0000NN`, records `file`, `path`, `board`, `grade`, `subject`, `source_type`, `status`. Current registry (`data/document_registry.json`): **75 documents** — Physics 41, Biology 23, Chemistry 11, Maths 0. Status distribution: **74 × `OCR_DONE`, 1 × `INDEXED` (`DOC000013`)**.

**Active extraction — Docling:** `src/ingestion/docling_extractor.py`
- Loads registry; applies pilot filter from `src/config/pilot_documents.py` (`PILOT_MODE`, `PILOT_DOCUMENTS`).
- `DocumentConverter` with `PdfPipelineOptions`: `generate_picture_images=True`, `generate_page_images=True`, `images_scale=2.0`.
- Per doc: converts PDF → writes `document.md` (markdown), `document.json` (full Docling model dump), `figures/FIG000001.png…` + `figure_manifest.json`.
- Resume support: skips docs where `document.md` and `document.json` already exist.
- On completion sets registry status to **`EXTRACTED`**.

**Legacy extraction — OCR:** `src/ingestion/pdf_to_text.py` (pypdf), `ocr_test.py` / `src/ingestion/clean_text.py` (pytesseract OCR). Registry statuses of **all 74 non-indexed docs are `OCR_DONE`** — i.e. they were OCR-processed historically but never advanced through the current Docling path to `EXTRACTED`.

---

## 4. Extraction → Staging

Staging folder per document:

```
data/Board/icse/class10/<subject>/<source_type>/staging/<DOCID>/
├── document.md            # Docling markdown export
├── document.json          # full Docling JSON (1.4 GB for DOC000013)
├── chunks.json            # semantic chunks (produced by chunk_builder)
├── embeddings.json        # optional debug embedding artifact
├── embeddings.npy         # numpy embedding array
├── figure_manifest.json
├── figures/FIG000001.png …
├── manifest.json
└── vectordb/              # Chroma "knowledge" collection (parallel path)
```

Artifact access is centralized in `src/knowledge/knowledge_repository.py` (`KnowledgeRepository.load_all()` → `document`, `chunks`, `figures`, `manifest`). Normalization of Docling objects lives in `src/knowledge/document_adapter.py` (`normalize_text_object`, `get_content_texts`, `get_normalized_pictures`, `get_normalized_tables`, `get_section_headers`).

---

## 5. Staging → Chunking

`src/ingestion/chunk_builder.py`:
- Loads `document.json` via `document_adapter.load_document(DOCUMENT_JSON)`.
- Reads normalized content texts via `document_adapter.get_content_texts(document)` (excludes `page_header` / `page_footer` labels).
- Iterates items; splits a new chunk whenever an item with **`label == "section_header"`** is encountered.
- Writes `chunks.json` to the staging folder.

**Chunk input is the Docling normalized text stream, NOT raw markdown** (the markdown-based loop is commented out in the file).

---

## 6. Exact Chunking Algorithm + Parameters

File: `src/ingestion/chunk_builder.py` — function `create_chunk(chunk_id, heading, content, page, label, parent, children, source_objects)`.

**Algorithm (section-header boundary split):**
1. `current_heading = "Document"`, `current_page = None`, empty `buffer` and `source_buffer`.
2. For each normalized text item:
   - If `item["label"] == "section_header"` → flush: join `buffer`; if `len(content) >= 30`, emit chunk (heading = previous `current_heading`, page = previous `current_page`, label = `"section_header"`, `parent=None`, `children=[]`, `source_objects=source_buffer.copy()`). Then reset buffers, set `current_heading = item["text"]`, `current_page = item["page"]`.
   - Else → append `item["text"]` to buffer and `item["id"]` to `source_buffer`.
3. After the loop, flush remaining buffer with the same ≥30 filter (label `"section_header"`).

**Exact parameters:**
- **chunk size/limits:** none — chunks are variable-length, bounded only by section size. Observed content lengths in `DOC000013/chunks.json`: **51 – 2957 chars** (median ~500–1000).
- **overlap:** **none** (no overlap logic).
- **splitting rules:** split on Docling `section_header` objects only. No paragraph/table/figure sub-splitting in this builder.
- **heading/section handling:** each chunk carries the **previous** section header as `heading`; the new header becomes the next chunk's heading. First chunk heading is the first section header text.
- **min-length filter:** chunks with content `< 30` chars are dropped (`len(content) >= 30`).
- **deduplication:** **none**.
- **`REBUILD_INDEX`:** in `create_vector_db.py`, `REBUILD_INDEX=False` (default) restricts indexing to registry status `== "EXTRACTED"`; `True` would also include `INDEXED`.

**Legacy chunker (NOT used by the live index):** `src/ingestion/chunk_text.py`
- `CHUNK_SIZE = 1000`, `CHUNK_OVERLAP = 200`.
- Pure character slicing with fixed window + overlap; chunk ID = MD5 of chunk text; metadata `chunk_number`, `chunk_size`. Contradicts ADR-009 (semantic) — see §13.

---

## 7. Chunk Metadata + IDs

Produced by `create_chunk()` in `src/ingestion/chunk_builder.py`; written to `chunks.json`:

| Field | Value | Example |
|-------|-------|---------|
| `id` | `CHUNK%06d` (sequential 1-based) | `CHUNK000001` |
| `heading` | previous section-header text | `The Nervous System` |
| `content` | joined body text | — |
| `page` | `item["page"]` (Docling `prov[0].page_no`) | `1` |
| `label` | `"section_header"` (always in practice) | `section_header` |
| `parent` | `None` | — |
| `children` | `[]` | — |
| `source_objects` | list of Docling text `id` (`self_ref`) per source item | — |
| `figure_refs` | `[]` (always empty in current builder) | — |
| `table_refs` | `[]` (always empty in current builder) | — |

**Chroma IDs** (set in `create_vector_db.py`) are **`<document_id>_<index>`**, e.g. `DOC000013_0`, `DOC000013_50` — a separate ID scheme from the `CHUNK000001` ids in `chunks.json`.

---

## 8. Chunking Artifacts / File Formats

- **Primary artifact:** `staging/<DOCID>/chunks.json` — JSON array of chunk objects (§7). 51 chunks for DOC000013.
- **Embedding artifacts:** `staging/<DOCID>/embeddings.json` (debug, `src/ingestion/embedding_builder.py`) and `staging/<DOCID>/embeddings.npy` (`src/embedding/embedding_builder.py`).
- **Vector DB artifacts:** `vector_db/chroma.sqlite3` + HNSW segment dirs (active); `staging/.../DOC000013/vectordb/chroma.sqlite3` (parallel `knowledge` collection); `vector_db_bad/chroma.sqlite3` (abandoned, 0 embeddings).

---

## 9. Embedding Implementation

- **Model:** `sentence_transformers.SentenceTransformer("all-MiniLM-L6-v2")` — declared in `src/ingestion/embedding_builder.py`, `src/embedding/embedding_builder.py`, `src/ingestion/create_vector_db.py`, `src/retrieval/vector_retriever.py`, `src/retrieval/retrieval_engine.py` (`MODEL_NAME = "all-MiniLM-L6-v2"`).
- **Dimensions:** **384** — verified read-only in Chroma `collections` table: `('icse_class10', 384)` and `('knowledge', 384)`.
- **Input embedded:** **only `chunk["content"]`** (heading/metadata are not part of the embedded text).
- **Normalization / settings:** none observed — no `normalize_embeddings`, no pooling args. Chroma default distance (L2) is used.
- **Index-time embedding:** `create_vector_db.py` calls `model.encode(chunk["content"]).tolist()` per chunk just before `collection.add(...)` — **the live index does not read `embeddings.npy`**; that file is a debug/parallel artifact.
- `convert_to_numpy=True` used in `src/embedding/embedding_builder.py` and `retrieval_engine.py`.

---

## 10. Chroma Indexing Implementation

**Active path — `src/ingestion/create_vector_db.py` (writes `icse_class10`):**
- Client: `chromadb.PersistentClient(path=VECTOR_DB_DIR)` where `VECTOR_DB_DIR = PROJECT_ROOT / "vector_db"` (`src/config/paths.py`).
- Collection: `get_or_create_collection(name="icse_class10")`.
- Reads `data/document_registry.json`; index filter: `status == "EXTRACTED"` (or `IN ["EXTRACTED","INDEXED"]` if `REBUILD_INDEX=True`).
- For each doc: loads `staging/<DOCID>/chunks.json`, then **per chunk**: `collection.add(ids=[f"{document_id}_{index}"], embeddings=[...], documents=[chunk["content"]], metadatas=[{document_id, subject, board, grade, source_type, heading}])`.
- **Behavior:** `collection.add(...)` one embedding per call (no batch, no upsert). Re-adding the same id would error in Chroma; no dedup guard in code.
- After each doc: sets registry `status = "INDEXED"` and saves registry.
- **Verified live state:** `vector_db/chroma.sqlite3` → 1 collection `icse_class10`, dimension 384, **51 embeddings** (only DOC000013). Collection metadata keys present in schema: `document_id`, `board`, `source_type`, `grade`, `subject`, `heading`.

**Parallel/legacy path — `src/embedding/vector_db_builder.py` (writes `knowledge`):**
- Client: `PersistentClient(path=DOCUMENT_FOLDER/"vectordb")` (DOC000013 staging).
- Collection: `get_or_create_collection(name="knowledge")`.
- Loads `KnowledgeRepository.load_all()` chunks + `embeddings.npy`; `collection.add(ids=[chunk["id"]], embeddings=embeddings.tolist(), documents=[chunk["content"]], metadatas=[{heading, page, figure_refs: json, table_refs: json}])`.
- **Verified live state:** `DOC000013/vectordb/chroma.sqlite3` → collection `knowledge`, 384-dim, **51 embeddings** (mirror of DOC000013 build). Note metadata here does **not** include `document_id`/`subject`/`board`/`grade`/`source_type`.

---

## 11. Retrieval Implementation

Three consumers, two collections:

1. **Production DRONA — `src/retrieval/knowledge_provider.py` → `get_collection()`**
   - `_COLLECTION_NAME = "icse_class10"`, `_DB_PATH = "./vector_db"`; returns `db.get_collection("icse_class10")`.
   - Wired at module load in **`src/batman_engine.py:151`** (`collection = get_collection()`).
   - Used for quiz generation: `collection.query(query_texts=[topic], n_results=2)` — **no `where=` filter**.

2. **Reusable service — `src/retrieval/vector_retriever.py` → `retrieve_context(question, top_k=3)`**
   - Collection `icse_class10` at `VECTOR_DB_DIR`; queries via `query_texts=[question]`, `n_results=top_k` (default **3**).
   - Returns `{context, metadata, statistics}`; `statistics` counts distinct `document_id` among hits.
   - **No `where=` / metadata / subject filter.**

3. **Legacy CLI — `src/retrieval/retrieval_engine.py` → `retrieve(question, top_k=5)`**
   - `DOCUMENT_FOLDER` = DOC000013 staging; client on `DOCUMENT_FOLDER/"vectordb"`; collection **`knowledge`**.
   - `collection.query(query_embeddings=[...], n_results=top_k)` (default **5**). **No `where=` filter.**
   - Consumed by `src/student_tutor.py:104` (`from src.retrieval.retrieval_engine import retrieve as retrieve_knowledge`; `build_retrieval_context(question, top_k=5)`).
   - Supporting: `src/retrieval/retrieval_router.py` (`should_retrieve(intent)` returns False only for `STUDY_PLAN`); `src/retrieval/retrieval_validator.py` (validates heading-match on 5 test questions against `retrieve(..., top_k=1)`).
   - `src/retrieval/chroma_search.py` and `src/retrieval/embeddings.py` are **empty**.

---

## 12. Subject Metadata / Filtering Status

- **Metadata exists and is populated:** `icse_class10` chunks carry `subject` in metadata (from registry via `create_vector_db.py`); every indexed chunk = `subject: "Biology"` (only DOC000013).
- **Filtering: NONE implemented.** Neither `knowledge_provider`/`batman_engine`, `vector_retriever`, nor `retrieval_engine` passes a `where=`/metadata filter. There is no subject-aware retrieval path in the live code.
- The `knowledge` collection (parallel path) carries **no** `subject`/`document_id` metadata at all, so subject filtering there is structurally impossible.

---

## 13. Legacy / Parallel Paths

| # | Path | File(s) | Status |
|---|------|---------|--------|
| 1 | Character-count chunker (1000/200) | `src/ingestion/chunk_text.py` | Legacy; not used by live index. Contradicts ADR-009 semantic mandate. |
| 2 | Embedding artifact builders | `src/ingestion/embedding_builder.py` (`embeddings.json`), `src/embedding/embedding_builder.py` (`embeddings.npy`) | Debug/parallel; live index embeds at index time instead. |
| 3 | `knowledge` Chroma collection | `src/embedding/vector_db_builder.py` → `DOC000013/vectordb/` | Parallel/legacy mirror (51 emb) of DOC000013; queried by `retrieval_engine.py`. |
| 4 | Legacy OCR extraction | `src/ingestion/pdf_to_text.py`, `ocr_test.py`, `clean_text.py` | Legacy; explains registry `OCR_DONE` statuses on 74 docs. |
| 5 | Legacy CLI tutor | `src/student_tutor.py` (uses `retrieval_engine`) vs production `src/batman_engine.py` (uses `knowledge_provider`) | Two live retrieval consumers hitting different collections. |
| 6 | Abandoned vector DB | `vector_db_bad/chroma.sqlite3` | 0 embeddings, empty collections. |
| 7 | Empty stub pipeline | `src/ingestion/pipeline_runner.py` | 0 bytes. |
| 8 | Empty retrieval modules | `src/retrieval/chroma_search.py`, `src/retrieval/embeddings.py` | Empty. |

`docs/main.md` §7.4 explicitly flags the legacy `vector_retriever.retrieve_context()` / `retrieval_engine.retrieve()` coexistence as a known gap pending dependency-check before retirement.

---

## 14. HCA Research Cross-Check

Compared against **`docs/main.md`** (HCA repository research/orientation document) and the prior probe **`docs/engineering/2026-08-29_drona_subject_content_probe.md`**.

| Claim in HCA research | Actual (this reconstruction) | Match |
|----------------------|------------------------------|-------|
| Vector DB = ChromaDB | ✓ `chromadb.PersistentClient`; `vector_db/` | MATCH |
| Embeddings = sentence-transformers `all-MiniLM-L6-v2` | ✓ model string identical across 5 modules; 384-dim verified | MATCH |
| ADR-010 `bge-m3` is target front-runner, **current is all-MiniLM-L6-v2** | ✓ ADR-010 "Proposed (NOT frozen)"; live model is all-MiniLM-L6-v2 | MATCH |
| ADR-007 lifecycle (RAW→…→INDEXED→ACTIVE) | ✓ registry statuses `OCR_DONE`/`EXTRACTED`/`INDEXED` are partial implementation of lifecycle | MATCH (partial — no `ACTIVE`/`ARCHIVED` observed) |
| ADR-008 v2 artifact structure | Partially ✓ (staging has `document.md`, `chunks.json`, `embeddings.json`, `figures/`); no `pages/`, `tables/`, per-doc `original.pdf` copy | PARTIAL |
| ADR-009 semantic chunking (no generic splitters) | ✓ live `chunk_builder.py` is section-header semantic; **BUT** legacy `chunk_text.py` (char 1000/200) still exists | MATCH for live path; legacy contradicts principle |
| Retrieval: validated `retrieve(question, top_k)` in `retrieval_engine.py` | ✓ exists; queries `knowledge` collection | MATCH |
| Legacy retrieval path (`vector_retriever.retrieve_context()`) coexists | ✓ confirmed both live | MATCH |
| Probe: `icse_class10`, 51 embeddings, 384-dim, 100% Biology, DOC000013 | ✓ independently verified read-only (51 emb; `icse_class10` dim 384; registry shows only DOC000013 INDEXED) | MATCH |
| Probe: `subject` metadata populated, only "Biology"; retrieval has no `where=` filter | ✓ confirmed | MATCH |
| Probe: Maths 0 docs; Physics 41 / Biology 23 / Chemistry 11 | ✓ registry count 75 (41/23/11/0) | MATCH |

**No discrepancy found** between this reconstruction and the HCA research document.

---

## 15. Confirmed Facts

1. Live index = ChromaDB collection **`icse_class10`** at `vector_db/`; **384-dim; 51 embeddings; 1 document (`DOC000013`, Biology textbook)** — verified read-only via `chroma.sqlite3` (`collections` table + `embeddings` count = 51).
2. **`src/ingestion/create_vector_db.py`** is the active indexer: per-chunk `model.encode(chunk["content"])` → `collection.add(ids="<DOCID>_<idx>", metadata=[document_id, subject, board, grade, source_type, heading])`; `REBUILD_INDEX=False`; registry filter `status=="EXTRACTED"`; sets `INDEXED`.
3. **Chunking = semantic**, `src/ingestion/chunk_builder.py`: split on `section_header` label; chunk fields `id=CHUNK%06d, heading, content, page, label, parent, children, source_objects, figure_refs=[], table_refs=[]`; min length 30; **no overlap, no size cap, no dedup**; variable lengths 51–2957 chars (DOC000013).
4. **Embedding model** `all-MiniLM-L6-v2` (sentence-transformers), 384-dim, input = `chunk["content"]` only; no normalization settings.
5. Registry `data/document_registry.json`: 75 docs (Physics 41, Biology 23, Chemistry 11, Maths 0); statuses 74×`OCR_DONE`, 1×`INDEXED`; **no doc in `EXTRACTED` state today**, so re-running `create_vector_db.py` with defaults would index nothing new.
6. Extraction: Docling (`src/ingestion/docling_extractor.py`) writes `document.md`/`document.json`/figures + `figure_manifest.json`; sets `EXTRACTED`; resume support. Legacy OCR (`pdf_to_text.py`/`ocr_test.py`) accounts for `OCR_DONE` statuses.
7. Retrieval consumers: production engine queries **`icse_class10`** (`knowledge_provider.get_collection` in `batman_engine.py:151`; `vector_retriever.retrieve_context` top_k=3); legacy CLI queries **`knowledge`** (`retrieval_engine.retrieve` top_k=5 in `student_tutor.py`).
8. **No subject / metadata filtering anywhere in retrieval.**
9. Parallel/legacy paths: `chunk_text.py`, `src/embedding/*` (`knowledge` collection, `embeddings.npy`), `vector_db_bad/` (0 emb), `pipeline_runner.py` (empty), `chroma_search.py`/`embeddings.py` (empty).
10. Cross-check vs `docs/main.md` and 2026-08-29 probe: **no discrepancy**.

---

## 16. Unknown / Not Verified

1. **Full historical ingestion order** — the sequence in which OCR vs Docling ran and which command produced DOC000013's index is not recorded in code; inferred from code + artifacts only.
2. **`knowledge_asset_builder.py` (CPS-006.3A)** — read, but its end-to-end invocation path (whether any runner drives it in production) was not fully traced; `chunk_builder.py` reads `document.json` directly, so the asset builder appears auxiliary.
3. **Exact chunk-level metadata actually stored in `icse_class10`** — schema keys verified; per-embedding metadata values confirmed for DOC000013 (all `subject=Biology`) but not enumerated for all 51 rows in this pass.
4. **Whether `create_vector_db.py` was the literal script that built the current 51-embedding index** — the metadata shape in the live index (`document_id/subject/board/grade/source_type/heading`) exactly matches `create_vector_db.py`, strongly supporting it, but the run itself is not logged.
5. **Chroma collection `icse_class10` distance function / HNSW config** — not inspected (read-only sqlite tables only); Chroma defaults assumed.
6. **Reason 74 docs remain `OCR_DONE`** (never advanced to `EXTRACTED`) — not determinable from code alone.

---

*End of reconstruction. No changes proposed. Per WP constraint, this report describes what currently exists in the repository.*
