Read-Only Reconstruction of DRONA Knowledge Ingestion / Chunking / Indexing

REPOSITORY
/media/amit/Phoebus/batman_student

AUTHORITATIVE CONTEXT
The attached/available Batman project research document identifies the live knowledge pipeline as:
- src/ingestion/
- src/knowledge/
- src/embedding/
- ChromaDB
- sentence-transformers / all-MiniLM-L6-v2

The repository is the source of truth. Do not rely on historical assumptions where live code differs.

OBJECTIVE

Perform a focused READ-ONLY technical reconstruction of the CURRENT implemented knowledge pipeline used by DRONA:

source documents
→ extraction
→ staging/artifacts
→ chunking
→ embeddings
→ Chroma indexing
→ retrieval

I specifically need the ACTUAL IMPLEMENTATION, not a generic architecture description.

INVESTIGATE ONLY WHAT IS NECESSARY

1. Locate the actual current ingestion pipeline entry point(s).
2. Locate the actual extraction implementation.
3. Locate the actual chunking implementation.
4. Determine the exact chunking algorithm and parameters:
   - chunk size/limits
   - overlap, if any
   - splitting rules
   - heading/section handling
   - metadata attached to chunks
   - chunk ID generation
   - any filtering/deduplication
5. Locate the actual embedding implementation:
   - model
   - dimensions
   - normalization/settings, if any
   - input used for embedding
6. Locate the actual Chroma indexing implementation:
   - collection name
   - persistence location
   - IDs
   - metadata
   - upsert/add behaviour
7. Trace the document registry and staging artifacts involved.
8. Locate the actual retrieval implementation and determine:
   - collection queried
   - top_k/defaults
   - metadata filtering
   - whether subject filtering exists
9. Identify any parallel/legacy ingestion, embedding, indexing or retrieval paths that could cause confusion.
10. Compare findings against the previously produced HCA repository research document and clearly flag any discrepancy.

IMPORTANT CONSTRAINTS

- READ-ONLY investigation.
- Do NOT modify source code.
- Do NOT modify documents.
- Do NOT move files.
- Do NOT ingest anything.
- Do NOT re-index Chroma.
- Do NOT alter Vector DB contents.
- Do NOT change configuration or secrets.
- Do NOT redesign or recommend implementation changes yet.
- Do NOT spend time analysing unrelated application modules.

TOKEN CONTROL

Use targeted inspection/search only.
Once the actual pipeline is established, stop exploring unrelated files.
Do not read the entire repository or large unrelated documents.

REPORT

Create:

/media/amit/Phoebus/batman_student/docs/2026-09-01_drona_knowledge_ingestion_chunking_indexing_report.md

The report must contain:

1. Executive Summary
2. Actual End-to-End Pipeline
3. Source → Extraction
4. Extraction → Staging
5. Staging → Chunking
6. Exact Chunking Algorithm + Parameters
7. Chunk Metadata + IDs
8. Chunking Artifacts / File Formats
9. Embedding Implementation
10. Chroma Indexing Implementation
11. Retrieval Implementation
12. Subject Metadata / Filtering Status
13. Legacy / Parallel Paths
14. HCA Research Cross-Check
15. Confirmed Facts
16. Unknown / Not Verified

For every important technical claim, include the exact repository file and relevant function/class name.

Do not propose changes in this report. This is a reconstruction of what CURRENTLY EXISTS.

Stop after the report is written.
