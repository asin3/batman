# CPS — Ram Baan: Unified Knowledge Ingestion Command

**Document status:** Draft for review — not approved for implementation  
**Project:** Batman Student  
**Scope:** Unified document-ingestion workflow  
**Basis:** Approved 18-step Ram Baan planning and inspection sequence; repository snapshots and user-provided inspection reports reviewed during this work.

---

## 1. Purpose

Define a single, reliable command—Ram Baan—to coordinate Batman Student's existing document-ingestion components. Ram Baan must discover and register source PDFs, identify documents requiring work, reuse valid artifacts, run the selected extraction and chunking stages, index validated chunks, update lifecycle status, recover safely from failures, and produce a consolidated execution report.

Ram Baan is an orchestrator. It must reuse the existing scanner, RapidOCR extractor, Chunk Builder, and central Vector Indexer rather than duplicate their responsibilities.

## 2. Business Flow

1. **Discover and register** — Run the existing Document Scanner against the designated source folders. Register new PDFs with unique document IDs and the existing metadata conventions. Preserve existing IDs and metadata.
2. **Select work** — Determine each document's earliest incomplete or invalid stage. Do not select solely by a legacy status label. Exclude documents only when their required artifacts and index records have been verified as valid.
3. **Resolve legacy records** — Treat `OCR_DONE` as a legacy status, not an ADR-007 lifecycle state. Inspect its artifacts and determine which ADR-007 stages are actually complete. Reuse only valid artifacts.
4. **Resolve existing indexed records** — Verify the chunk artifact and corresponding ChromaDB records before skipping an `INDEXED` document. If verification fails, resume from the earliest invalid stage.
5. **Extract** — Use RapidOCR as the active extraction engine. Validate the generated artifacts before continuing. Docling must remain visible as an option in the UI, but its execution must be disabled.
6. **Build chunks** — Use the existing Chunk Builder. Validate the output before indexing.
7. **Index** — Use the existing central Vector Indexer and its embedding/ChromaDB approach. Index only validated chunks and verify stored records before marking a document `INDEXED`.
8. **Recover and continue** — Isolate document-level failures so one document does not prevent other eligible documents from being processed. Record the failed stage and error so a later run can resume safely.
9. **Report** — Produce a consolidated run report, including outcomes for each document and overall execution status.

## 3. Lifecycle and Status Governance

Follow the frozen ADR-007 lifecycle exactly:

`RAW → REGISTERED → PARSED → METADATA_ENRICHED → CHUNKED → EMBEDDED → INDEXED → ACTIVE → ARCHIVED`

- Do not introduce `EXTRACTED` as a lifecycle state.
- Do not treat `OCR_DONE` as a valid lifecycle state; resolve it by inspecting artifacts and processing evidence.
- Processing attempts, timestamps, engine details, errors, and artifact references belong in processing metadata, not in new lifecycle states.
- Mark `INDEXED` only after ChromaDB verification succeeds and the registry update is persisted successfully.
- Existing `INDEXED` records must be verified before they are skipped.
- Do not silently change ADR-007. Any apparent conflict between the existing implementation and ADR-007 must be resolved in the implementation design while preserving the frozen governance requirement.

## 4. Functional Requirements

### 4.1 Document discovery and registration

- Reuse `document_scanner.py` and its established source-folder conventions.
- Recursively discover designated `source` folders using the scanner's existing exclusions.
- Register newly discovered PDFs without creating duplicate document IDs or duplicate path records.
- Preserve existing document IDs and metadata for already registered paths.
- New registrations begin at `RAW`, consistent with the existing registration convention.
- Scanning and registration must not independently trigger a second ingestion workflow.

### 4.2 Pending-document selection

- Select documents based on verified stage completion, not a simple status filter.
- Identify the earliest incomplete or invalid stage for each document.
- Reuse existing artifacts only after validation.
- Do not blindly reprocess `OCR_DONE` or `INDEXED` records.
- Avoid unnecessary reprocessing of the known RapidOCR reference document `DOC000098` when its artifacts and index records pass verification.

### 4.3 RapidOCR extraction and artifact validation

- Reuse the existing RapidOCR extractor.
- Validate required Markdown, structured JSON, page records, page images, and figure manifest before chunking.
- Check document identity, source filename, page-count consistency, and referenced page-image existence/non-empty content.
- Reject missing, empty, corrupt, or mismatched artifacts.
- The current RapidOCR figure manifest records page images; it does not establish structured understanding or extraction of diagrams, tables, or figures. Do not claim that it does.
- Docling execution remains disabled. Do not spend implementation effort fixing Docling defects within this CPS.

### 4.4 Chunk building and validation

- Reuse the existing Chunk Builder.
- Preserve document identity and source references.
- Validate that the chunk output is readable, is a non-empty list, contains valid chunk objects and non-empty content, and has unique chunk identifiers.
- Ensure required metadata is present in accordance with ADR-007 and the applicable Knowledge Asset Contract, including Document ID, Board, Class, Subject, Source Type, Chapter, Topic, Page, and Chunk Number.
- Do not index invalid or incomplete chunk output.
- Preserve existing chunking behavior unless a change is necessary to meet the governing contracts and is explicitly included in the approved implementation.

### 4.5 Vector indexing and verification

- Reuse the central Vector Indexer, embedding model configuration, ChromaDB persistence configuration, and established collection conventions.
- Index only documents whose chunks pass validation.
- Maintain stable chunk/vector IDs and retry-safe upsert behavior.
- Verify the expected stored IDs, count, and content after upsert. Include metadata verification where required by the governing contract and implementation design.
- Persist `INDEXED` only after index verification succeeds.
- A failed indexing operation must not falsely advance the document lifecycle.

### 4.6 Failure handling and recovery

- Catch failures at the individual-document level in extraction, chunking, and indexing stages.
- Continue processing other eligible documents after a document-level failure where safe.
- Record document ID, failed stage, attempt status, timestamp, error details, and artifact references in processing metadata.
- Preserve valid artifacts from earlier completed stages.
- On retry, resume from the earliest incomplete or invalid stage rather than restarting the entire document without reason.
- Ensure interrupted or partial runs do not leave a document falsely marked as completed.

### 4.7 Execution report

Produce a consolidated report for every Ram Baan run containing:

- Run identifier and execution timestamps.
- Discovery and registration totals.
- Documents selected, already complete, and skipped, with reasons.
- Per-stage success and failure totals for extraction, chunking, and indexing.
- Per-document final outcome, final lifecycle status, failed stage, and error where applicable.
- Overall result that distinguishes successful completion, completion with document-level errors, and fatal run-level failure.
- A persisted report artifact under the Batman repository's `tmp` folder for the run output. Do not write temporary output outside the repository's root `tmp` folder.

## 5. Advantages

- One entry point for the complete ingestion workflow.
- Reuses existing components and avoids duplicate implementations.
- Reduces manual coordination between scanner, extraction, chunking, and indexing.
- Supports safe retries through stage-level artifact validation.
- Reduces unnecessary reprocessing of completed documents.
- Makes document-level failures visible without unnecessarily stopping the full batch.
- Aligns lifecycle reporting with ADR-007.
- Provides a consolidated operational view of each run.

## 6. Disadvantages, Risks, and Controls

| Risk / limitation | Control or treatment |
|---|---|
| Existing components use inconsistent status conventions, including `EXTRACTED` and legacy `OCR_DONE`. | Ram Baan must map processing evidence to ADR-007 lifecycle stages; do not add lifecycle states. |
| Existing chunk output may not contain all ADR-007 metadata. | Validate required metadata before indexing; make only the changes necessary to meet the governing contract. |
| Existing artifact validation does not prove OCR accuracy or semantic completeness. | Validate structural integrity and report this limitation; do not claim OCR correctness from file presence alone. |
| RapidOCR page images do not guarantee structured capture of diagrams, tables, or figures. | Preserve available page-image references and state the limitation. Structured figure/table extraction is not assumed in this scope. |
| Existing index verification may not verify every metadata/vector property. | Define and implement verification against the applicable contract before marking `INDEXED`. |
| A partial run may leave artifacts or processing metadata in an intermediate state. | Use stage-level validation, per-document error recording, and retry-safe processing. |
| Scanner currently writes registry/source metadata directly. | Preserve current behavior unless atomicity changes are explicitly justified and approved; protect against inconsistent updates in the orchestrator. |
| Existing pilot defaults may restrict execution to a single document. | Ram Baan's production/full-run behavior and any explicit pilot behavior must be unambiguous in its command interface. |
| ChromaDB availability, embedding model loading, or disk interruptions can cause failures. | Record the failed stage and permit safe retry without falsely advancing lifecycle status. |

## 7. Scope Boundaries

### Included

- One Ram Baan execution entry point and command.
- Scanner integration and registration of new PDFs.
- Lifecycle-aware selection and stage-level recovery.
- Legacy `OCR_DONE` resolution.
- Verification of existing `INDEXED` documents.
- RapidOCR extraction and artifact validation.
- Chunk Builder integration and chunk validation.
- Central Vector Indexer integration and post-index verification.
- Per-document failure handling.
- Consolidated execution reporting.
- Tests for new, completed, legacy, failed/interrupted, multiple-document, retry/idempotence, and Docling-disabled scenarios.

### Excluded

- Rebuilding or replacing the existing scanner, RapidOCR extractor, Chunk Builder, embedding model, or central Vector Indexer.
- Enabling or repairing Docling execution.
- Redesigning the Batman knowledge architecture or changing frozen ADRs.
- Introducing agents, cloud infrastructure, additional databases, or unrelated frameworks.
- Claiming semantic OCR accuracy or structured diagram/table understanding that the current extraction output does not provide.
- Unrelated cleanup, deletion of backups, or modification of unrelated working-tree changes.

## 8. Command and Execution Expectations

The implementation must provide one clear Ram Baan command that invokes the unified workflow. The exact command syntax, supported flags, defaults, and pilot/full-run behavior must be finalized during implementation design and documented before release.

The command must:

- Run the scanner first.
- Select eligible documents using stage-level validation.
- Use RapidOCR as the active engine.
- Keep Docling execution disabled.
- Continue safely across document-level failures.
- Return a meaningful overall result and persist the run report.
- Use the repository's established Python environment (`.venv312`) and project conventions.

All temporary files and execution reports must remain under the Batman repository's root `tmp` folder unless an existing component's established artifact location is part of the knowledge repository structure.

## 9. Acceptance Criteria

The CPS is considered implemented only when the following are demonstrated:

1. A new PDF is discovered and registered once with a unique document ID and initial `RAW` status.
2. A valid completed document is skipped without unnecessary reprocessing.
3. A legacy `OCR_DONE` document is assessed from its artifacts and resumes from the earliest incomplete/invalid ADR-007 stage.
4. An `INDEXED` document is skipped only after chunk and ChromaDB records pass verification.
5. A document with invalid extraction artifacts is not chunked or indexed.
6. A document with invalid or incomplete chunks is not indexed.
7. RapidOCR is used for extraction; Docling execution cannot be triggered by the Ram Baan command.
8. A failure in one document does not prevent other eligible documents from completing where safe.
9. A retry does not create duplicate chunk/vector records and resumes from the correct stage.
10. `INDEXED` is persisted only after successful ChromaDB verification.
11. The report accurately identifies per-document outcomes, stage counts, skips, failures, and overall run status.
12. The known `DOC000098` reference run is verified without being needlessly reprocessed.
13. Tests cover the scenarios listed in the included scope.
14. The final implementation conforms to ADR-007 and applicable Batman governance documents.

## 10. Reference Run: DOC000098

The inspected reference report identifies:

- Document: `Ch5- Quadratic Equations.pdf`
- Document ID: `DOC000098`
- Board / Class / Subject: ICSE / 10 / Maths
- Extraction engine: RapidOCR
- Registry status: `INDEXED`
- Processing status: `completed`
- Artifact files: `chunks.json`, `document.json`, `document.md`, `figure_manifest.json`, and 19 page images
- Chunk count: 57

This inspection confirms the registry values, artifact inventory, and chunk count reported in the uploaded Step 18 verification output. It does not independently prove the current ChromaDB contents, chunk metadata completeness, or semantic accuracy. Those remain verification requirements for the implementation tests.

## 11. Implementation Sequence

Implementation must follow the approved 18-step Ram Baan sequence. The inspection portion is complete. The remaining work is implementation and verification within that same approved sequence—not a second, additional 18-step plan.

No source-code changes are authorized by this draft. Implementation may begin only after this CPS is reviewed and explicitly approved.

## 12. Approval

**CPS decision:** Pending user review.  
**Implementation authorization:** Not granted by this draft.  
**Approved scope changes:** None recorded.

---

## Appendix A — Existing components identified for reuse

- `src/ingestion/document_scanner.py`
- `src/ingestion/pipeline_runner.py`
- `src/ingestion/rapidocr_extractor.py`
- `src/ingestion/rapidocr_document_adapter.py`
- `src/ingestion/chunk_builder.py`
- `src/ingestion/artifact_paths.py`
- `src/ingestion/create_vector_db.py`
- `src/config/pilot_documents.py`

These paths were identified during the repository inspection. Their live state must be rechecked before implementation, in accordance with the Batman Inspect Before Modify principle.
