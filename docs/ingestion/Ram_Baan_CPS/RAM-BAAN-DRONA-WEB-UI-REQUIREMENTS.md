# Ram Baan — DRONA Web UI Requirements

**Document type:** Product / Functional Requirements  
**Status:** Requirements draft for implementation  
**Product:** Batman Student  
**Interface:** DRONA (existing Streamlit application)  
**Date:** 25 December 2026

---

## 1. Purpose

Replace the command-line experience for Ram Baan with a visual workflow inside DRONA. The user must be able to upload academic PDFs into the correct Batman knowledge folder, review pending documents, choose which documents to process, and see clear live progress while ingestion runs.

Ram Baan remains the ingestion orchestrator. DRONA is its user interface; the existing ingestion components remain responsible for scanning, extraction, chunking, embedding, and indexing.

## 2. User workflow

### A. Choose the destination

The interface presents the existing knowledge hierarchy:

1. Board
2. Class
3. Subject
4. Knowledge source/category (for example: Textbook, Notes, PYQ, Question Bank, References, Sample Solved Papers)

For each level, the user can either:
- select an existing value; or
- choose **Create new** and enter a new value.

The interface must show the resolved destination before upload. It must not silently create a different folder or guess missing hierarchy values.

### B. Upload PDFs

- Accept PDF files (single or multiple).
- Show selected filenames and file sizes before saving.
- Save each PDF into the selected hierarchy's existing `source/` folder.
- Create the required hierarchy and `source/` folder only when the user explicitly created a new destination.
- Preserve the existing Batman folder convention and Document Scanner expectations.
- Prevent accidental overwrite of an existing file. A duplicate filename/path must be reported and resolved explicitly.
- Validate file type and reject empty or invalid PDFs with a clear message.
- After saving, register/discover documents through the existing Document Scanner and show their Document IDs.

### C. Review pending documents

Show a table/list of documents eligible for ingestion, including:
- selection checkbox;
- Document ID;
- filename;
- Board / Class / Subject / source category;
- current lifecycle status;
- processing status / last error, where available.

The user explicitly selects the documents to process. Provide clear **Select all pending** and **Clear selection** actions.

Already completed and verified documents must not be presented as pending work. Legacy or inconsistent records must be identified distinctly and handled according to the Ram Baan recovery rules. Do not silently reprocess valid indexed documents.

### D. Process selected documents

- Processing starts only after the user presses **Process selected**.
- Show the selected-document count and destination/context before the final action.
- Use RapidOCR as the active extraction engine. Docling execution remains disabled.
- Process documents through the existing Ram Baan orchestration and existing ingestion components; do not duplicate those engines in the UI.
- Isolate failures per document so one failed PDF does not prevent other selected PDFs from being attempted, subject to the existing pipeline's recovery guarantees.
- Prevent accidental concurrent Ram Baan runs.

### E. Live animated progress

While processing, the interface should visibly communicate what is happening. Use a clear stage tracker with animated progress/spinner/status changes, not a terminal log as the primary user experience.

Show these stages for each document:
1. Registering / confirming document identity
2. RapidOCR extraction (include page progress where available)
3. Extraction artifact validation
4. Semantic chunk building
5. Chunk validation
6. Embedding
7. Vector indexing
8. Index verification and lifecycle update
9. Completed or failed

Also show:
- current document and overall batch progress;
- completed / failed / remaining counts;
- concise human-readable activity messages;
- elapsed time;
- a final per-document result.

Progress must reflect actual stage events/results. Do not animate fabricated percentages or claim a stage is complete before the underlying operation confirms it.

### F. Completion report

At the end, show:
- documents selected, completed, failed, and skipped;
- final status and error reason for each document;
- chunk/index counts where returned by the pipeline;
- report file location under the repository's `tmp/` folder.

Allow the user to inspect the result without needing to read CLI output.

## 3. DRONA integration

- Integrate as a dedicated **Knowledge Ingestion / Ram Baan** workspace within the existing DRONA Streamlit application.
- Do not replace or disrupt existing Learn, Super Chat, Quiz, Progress, authentication, or navigation behavior.
- Keep the existing DRONA entry point (`src/ui/app.py`) and existing app architecture.
- Keep UI code separate from ingestion orchestration. The UI calls the Ram Baan service/API; it must not contain OCR, chunking, embedding, or ChromaDB implementation logic.
- Respect the current single-user/local-first Batman deployment and existing authorization model. Ingestion controls must not be exposed as an unrestricted student action.
- Use the existing Streamlit UI conventions. Any custom animation/CSS must be reconciled with the project's frozen UI conventions before implementation; do not introduce a parallel frontend framework.

## 4. Folder and metadata rules

The destination follows the existing data hierarchy, for example:

`data/Board/icse/class10/physics/textbook/source/`

A new destination must follow the same structure:

`data/Board/<board>/class<class>/<subject>/<source_type>/source/`

The implementation must use the existing document registration and metadata conventions. It must not create an alternative registry or a second source of truth.

## 5. Ingestion and governance rules

- Follow the accepted ADR-007 lifecycle:
  `RAW → REGISTERED → PARSED → METADATA_ENRICHED → CHUNKED → EMBEDDED → INDEXED → ACTIVE → ARCHIVED`.
- Processing attempt details and errors belong in processing metadata, not invented lifecycle states.
- Use RapidOCR; Docling remains unavailable for execution in this workflow.
- Reuse the existing Document Scanner, RapidOCR extractor, Chunk Builder, central Vector Indexer, and Ram Baan orchestration.
- Verify existing indexed documents before skipping them.
- Validate extraction artifacts and chunks before indexing.
- Preserve document IDs and existing metadata.
- Do not overwrite PDFs or valid artifacts without an explicit, governed recovery decision.
- All temporary output and execution reports must remain under the Batman repository's root `tmp/` folder.
- Do not move source PDFs into Git or change existing folder naming conventions.

## 6. Error and recovery behavior

- Invalid PDF: reject before registration and explain why.
- Duplicate destination filename: do not overwrite; ask the user to resolve it.
- Upload/save failure: report the file and destination; do not claim it was registered.
- Extraction/chunk/index failure: show the failed stage and concise error; continue with other selected documents when safe.
- Interrupted run: show that the run was interrupted and require a fresh status/recovery check before retry.
- Existing valid indexed document: show as completed/skipped, not pending.
- Unknown or inconsistent lifecycle status: flag for recovery review; do not guess.

## 7. Acceptance criteria

1. User can select an existing Board/Class/Subject/source category.
2. User can create a new Board/Class/Subject/source category explicitly.
3. Uploaded PDFs are saved under the correct existing `source/` folder convention.
4. Duplicate files are never silently overwritten.
5. Scanner registration assigns/retains Document IDs and metadata correctly.
6. User sees the pending-document list before processing.
7. User can select one, several, or all pending documents.
8. No ingestion starts merely because a PDF was uploaded.
9. Processing runs only for the selected documents.
10. UI shows truthful stage-by-stage progress and page progress where available.
11. One document failure does not silently mark the whole batch successful.
12. Final per-document outcomes and batch counts are visible.
13. Existing DRONA features and authentication continue to work.
14. No parallel OCR, chunking, embedding, or vector-index implementation is introduced in the UI.
15. All generated temporary files/reports are kept under repository-root `tmp/`.

## 8. Out of scope for this increment

- Replacing Streamlit with a separate React/Next.js frontend.
- Cloud document storage or multi-user collaboration.
- Student-facing access to ingestion administration.
- Enabling Docling execution.
- Redesigning Batman's knowledge lifecycle or vector database.
- Building other Baan workflows.

## 9. Implementation sequence

1. Inspect the current DRONA app entry point, navigation, authentication/authorization, and UI conventions.
2. Inspect the current Ram Baan executable and its callable interface against the approved Ram Baan CPS.
3. Define the upload/destination service and connect it to existing folder/registry conventions.
4. Build the DRONA ingestion workspace UI.
5. Add truthful progress events from Ram Baan/pipeline stages for UI display.
6. Add pending-document selection and safe execution controls.
7. Add completion/error reporting.
8. Test existing destination, new destination, duplicate upload, one/multiple PDFs, selective processing, completed-document skipping, failures, and interruption/recovery.
9. Verify existing DRONA pages and authentication remain unaffected.

## 10. Files likely to be involved

Final paths must be confirmed by inspecting the live repository before edits.

- `src/ui/app.py` — existing DRONA entry point; integrate navigation/page.
- `src/ui/` — dedicated Ram Baan UI module/component, location to be confirmed.
- `src/ingestion/ram_baan.py` — orchestration entry point/service.
- Existing scanner, extraction, chunk builder, indexer, and pipeline modules — reuse and add progress reporting only where required.
- `docs/ingestion/` — this requirement document.
- `tmp/` — runtime reports and temporary outputs only.

**Implementation guardrail:** Do not overwrite or refactor existing DRONA files until their current contents and working-tree status have been inspected. Preserve unrelated user changes.
