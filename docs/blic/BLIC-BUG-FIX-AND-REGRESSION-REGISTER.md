# BLIC — Bug-Fix and Regression Evidence Register

**Requirement:** #27 — Consolidated BLIC bug-fix register and regression evidence
**Scope:** BLIC Phase 1, Phase 3 and Phase 4
**Prepared:** 29 December 2026

## 1. Consolidated Evidence Register

| ID | Area / Fix or Control | Existing Evidence | Status |
|---|---|---|---|
| BF-01 | Document identity and academic classification | Phase 1 completion report: automatic document ID, taxonomy validation, metadata/registry handling and repeat-scan duplicate prevention validated. | PASS |
| BF-02 | Dynamic folder preview and creation | Phase 1 report confirms preview, confirmation-required creation and isolated workflow validation. Folder-manager regression cases identified. | PASS |
| BF-03 | Upload validation and file safety | Phase 1 isolated upload workflow passed. Eight upload-service test methods identified, covering invalid PDFs, duplicate filenames, overwrite prevention, rollback and path containment. | PASS |
| BF-04 | Controlled execution, timeout and worker cleanup | Phase 3 consolidated regression confirmed watchdog, worker termination and cleanup. | PASS |
| BF-05 | Selective page retry and retry API integration | Phase 3 regression confirmed retry reaches the extractor, API exposure and Ram Baan forwarding. | PASS |
| BF-06 | Indexing verification and lifecycle promotion | Phase 3 regression confirmed upsert-result verification and lifecycle promotion after successful indexing. | PASS |
| BF-07 | Environment isolation | Phase 3 path-containment validation and BDEA WP-06 evidence: Dev/Production separation and 12/12 final validation checks. | PASS |
| BF-08 | Live ingestion progress and UI state rendering | Phase 4 JavaScript and synthetic UI validation; browser progress rendering confirmed. | PASS |
| BF-09 | SSE progress event distribution | Phase 4 progress-service subscriber distribution validated. | PASS |

## 2. Regression Test Inventory

Exactly three active Python test files were identified under `tests/`, containing 31 test methods.

| Test File | Methods | Coverage |
|---|---:|---|
| tests/ingestion/test_document_scanner.py | 12 | Registration, identity, taxonomy and repeat-scan behavior |
| tests/ingestion/test_folder_manager.py | 11 | Folder preview, creation, validation and idempotency |
| tests/ui/blic/test_upload_service.py | 8 | Upload validation, duplicate prevention, rollback and path safety |
| **Total** | **31** | |

**Important:** The 31 methods were inventoried, not freshly executed as part of this evidence consolidation. Their existence does not establish that all currently pass.

## 3. Known Validation Limitations

| ID | Limitation | Evidence Status |
|---|---|---|
| L-01 | Actual HTTP SSE event delivery through the browser | Not tested in Phase 4 |
| L-02 | Live RapidOCR ingestion and real page-event delivery | Not tested |
| L-03 | Real checkpoint recovery | Not tested |
| L-04 | Live OCR retry and Production indexing | Not tested |
| L-05 | Real ChromaDB integration during Phase 3 regression | Not tested |
| L-06 | Full academic authority configuration beyond School/ICSE | Pending, as recorded in Phase 1 |
| L-07 | Current execution result of the 31 inventoried Python test methods | Not established in this consolidation |

## 4. Evidence Exclusions

- WP-HCA-006-DISPATCH-UNBOUNDLOCAL-FIX-REPORT.md concerns the HULK/Janus dispatcher, not BLIC. It is excluded.
- Backup copies of BDEA progress documents are not independent validation evidence.
- Phase 3 and Phase 4 synthetic/source-level checks are not represented as live ingestion tests.

## 5. Requirement #27 Assessment

Existing evidence supports a consolidated record of implemented BLIC controls and regression validation.

The available evidence does not establish a complete, traceable list of individual defects, original symptoms, fixes and corresponding regression tests.

Current assessment:

- Existing implementation and validation evidence: Consolidated.
- 31 Python test methods: Identified; not freshly executed here.
- Documented limitations: Recorded.
- Individual defect-to-fix traceability: Not fully established.
- Requirement #27: Pending formal closure review.
