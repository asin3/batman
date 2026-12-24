# Batman Student — M1–M6 Ingestion and Retrieval Validation Report

**Document type:** Validation / Engineering Evidence Report  
**Status:** M6 complete — PARTIAL PASS  
**Scope:** Knowledge ingestion pipeline and Batman runtime retrieval validation  
**Target repository location:** `docs/validation/M1-M6-Ingestion-Retrieval-Validation-Report.md`  
**Prepared:** 24 December 2026

---

## 1. Purpose

This report consolidates the observed implementation and validation evidence from milestones M1–M6. It records successful checks, partial-pass findings, known limitations, and items to carry into M7.

This is an evidence report, not an Architecture Decision Record (ADR). It does not authorize implementation changes.

## 2. Executive outcome

| Milestone | Scope | Outcome |
|---|---|---|
| M1 | Document discovery and registration | Complete |
| M2 | Document extraction | Complete at implementation level |
| M3 | Artifact validation and chunk generation | Complete at implementation level |
| M4 | Embedding and vector indexing | Complete at implementation level |
| M5 | End-to-end pipeline runtime validation | PASS |
| M6 | Runtime retrieval verification | PARTIAL PASS |

**Overall:** The ingestion pipeline successfully processed and indexed the authorized DOC000098 pilot while preserving existing ChromaDB records. Batman's runtime retrieval path connects to the indexed collection and returns document-attributed results. However, semantic relevance, ranking, OCR content integrity, and rejection of irrelevant results remain insufficiently demonstrated.

## 3. M1–M4 implementation status

The work completed before M5 established the following:

- Document scanner and document registry were implemented.
- The registry had 104 registered documents at the M1 checkpoint.
- Extraction components included Docling and RapidOCR.
- Artifact generation and chunk generation were integrated into the ingestion workflow.
- Embedding and ChromaDB indexing were integrated into the pipeline.

These are implementation-level completion statements. M5 was the targeted runtime validation of the integrated workflow.

## 4. M5 — End-to-end ingestion validation

### 4.1 Authorized pilot

- **Document ID:** `DOC000098`
- **Source file:** `Ch5- Quadratic Equations.pdf`
- **Extraction engine:** RapidOCR
- **Pages processed:** 19
- **Semantic chunks generated:** 57
- **Chunks indexed:** 57
- **Failed:** 0
- **Skipped:** 0
- **Pipeline result:** `PIPELINE COMPLETE`

### 4.2 Artifact checks

The following artifacts were verified as present and non-empty:

- `document.md`
- `document.json`
- `figure_manifest.json`
- `chunks.json`

Additional checks recorded:

- Schema: `batman.rapidocr-extraction.v1`
- Document identity matched `DOC000098`.
- Source filename matched the pilot PDF.
- Page count and page array both represented 19 pages.
- Figure manifest identified RapidOCR and the matching document ID.

### 4.3 ChromaDB preservation

| Check | Result |
|---|---:|
| Baseline records | 88 |
| Records after pilot | 145 |
| Baseline records missing | 0 |
| New records | 57 |
| New records belonging to DOC000098 | 57 |
| Unexpected new records | 0 |
| Duplicate records | 0 |

**M5 outcome: PASS.** All 88 baseline records were preserved and the 57 new DOC000098 chunks were indexed.

## 5. M6 — Runtime retrieval verification

### 5.1 Step 1/5 — Runtime and database baseline

Verified:

- Batman runtime database path: `/media/amit/Phoebus/batman_student/vector_db`
- Indexer database path: `/media/amit/Phoebus/batman_student/vector_db`
- Same physical database: `True`
- Collection: `icse_class10`
- Collection count at baseline: 145
- DOC000098 records: 57

**Outcome: PASS.**

### 5.2 Actual runtime retrieval path inspected

The runtime flow in `src/batman_engine.py`:

1. Uses `should_retrieve(intent)` from `src/retrieval/retrieval_router.py`.
2. Loads the collection through `src/retrieval/knowledge_provider.py`.
3. Calls ChromaDB `collection.query(query_texts=[question], n_results=2)`.
4. Joins the returned document text into the context.

The inspected knowledge provider uses collection `icse_class10` and relative database path `./vector_db`, resolving to the same repository database in the baseline check.

The runtime query shown in the inspected code has no document-ID filter and no demonstrated relevance threshold or irrelevant-result rejection step.

The M6 tests exercised the same collection query operation and parameters. They did **not** execute the complete user-interface-to-intent-classifier-to-LLM conversational flow.

### 5.3 Step 2/5 — Ten direct retrieval queries

Ten queries were executed, each requesting top-K 2. All ten returned two results (20 result slots total). All 20 results were attributed to DOC000098.

| Query area | Observed result |
|---|---|
| Definition | Retrieved a formula-section heading and solution-set content; no direct definition ranked first |
| Standard form | Retrieved a formula heading and chapter syllabus content; incomplete answer |
| Identification | Retrieved chapter/syllabus content; direct identification explanation not ranked |
| Coefficients | Retrieved the definition chunk containing `ax² + bx + c = 0` and coefficient references |
| Roots | Retrieved related but indirect content; no strong direct explanation in top two |
| Factorisation | Retrieved factorisation procedure steps |
| Quadratic formula | Retrieved formula section; OCR damaged the mathematical rendering |
| Discriminant | Retrieved solution-set content and MCQs containing discriminant questions; no clear explanatory chunk |
| Worked example | Retrieved a section heading rather than a worked solution |
| Application | Retrieved section/chapter headings rather than a clear application problem |

**Outcome: PARTIAL.** Retrieval execution worked, but relevance and coverage were inconsistent.

### 5.4 Step 3/5 — Relevance evaluation

Qualitative review of the 10 query results found:

- Direct definition and explanation retrieval was inconsistent.
- Coefficient and factorisation queries returned useful content.
- Formula retrieval found the relevant section, but mathematical OCR damage reduced readability.
- Discriminant retrieval did not return a clear explanatory passage.
- Worked-example and application queries did not return the requested type of content.
- The same section-heading chunk appeared repeatedly in several top-two result sets, indicating ranking weaknesses.

**Outcome: PARTIAL.** The assessment was qualitative; no measured accuracy percentage or formal benchmark score was established.

### 5.5 Step 4/5 — Cross-document and isolation checks

| Test | Evidence | Assessment |
|---|---|---|
| DOC000098 quadratic retrieval | Both returned chunks belonged to DOC000098 | PASS |
| DOC000097 retrieval | A stored DOC000097 seed chunk was queried; DOC000097 was returned first | PASS, with qualification |
| Unrelated photosynthesis query | Returned two chunks from DOC000013 about reflexes and the nervous system | PARTIAL / relevance failure |
| Source attribution | `document_id` was present on all four results inspected in the attribution check | PASS |
| Collection preservation | 145 records before and after | PASS |

**Important interpretation of the photosynthesis test:** The query asked about photosynthesis, but the nearest returned chunks concerned reflexes and the nervous system in DOC000013. This does not mean photosynthesis content was present in an algebra textbook. It demonstrates that the retrieval call returned nearest-neighbour results even though the returned text did not answer the query. No effective rejection of irrelevant results was demonstrated.

**DOC000097 qualification:** The seed text was only `UNIT 2 : ALGEBRA` (plus a page marker). The query therefore proved that a DOC000097 record could be retrieved from its own stored text, but it was not a strong test of meaningful topic-level retrieval from DOC000097.

**Outcome: PARTIAL.**

### 5.6 Step 5/5 — Evidence consolidation

M6 was completed with a PARTIAL PASS outcome. The evidence supports runtime connectivity, basic retrieval execution, cross-document result availability, source attribution, and collection preservation. It does not support a claim that retrieval is consistently relevant or safe to use without further validation.

## 6. Consolidated issue register

| Issue ID | Finding | Evidence / impact | Status |
|---|---|---|---|
| M6-01 | Weak semantic relevance | Multiple questions returned related headings or indirect content instead of direct answers | Open |
| M6-02 | Weak ranking | A section-heading chunk repeatedly appeared above more useful explanatory content | Open |
| M6-03 | OCR damage in mathematical content | Formula rendering and mathematical symbols were visibly corrupted in retrieved text | Open |
| M6-04 | Weak worked-example retrieval | Worked-example query returned a section heading, not a worked solution | Open |
| M6-05 | Weak application-question retrieval | Application query returned chapter headings, not a clear application problem | Open |
| M6-06 | No demonstrated irrelevant-result rejection | Photosynthesis query returned unrelated nervous-system chunks from DOC000013 | Open |
| M6-07 | Limited top-K context | Runtime currently requests two results; broader coverage has not been validated | Open / unassessed |
| M6-08 | DOC000097 cross-document test was weak | Seed text was only a short unit heading and page marker | Validation limitation |
| M6-09 | Full conversational runtime not tested in M6 | UI-to-intent-classifier-to-LLM flow was outside this M6 test scope | Not tested |

### 6.1 What was not found or not established

- No baseline ChromaDB record loss was observed during M5 or M6.
- No duplicate or unexpected new records were observed in the M5 pilot check.
- No collection count change was observed during M6.
- The M6 evidence does not establish that every indexed document is semantically retrievable.
- The M6 evidence does not establish that Batman can reliably detect when no relevant textbook content exists.
- The M6 evidence does not establish end-to-end answer quality from the complete conversational runtime.

## 7. Constraints preserved during validation

The following controls were maintained:

- No retrieval implementation changes during M6.
- No embedding-model changes.
- No ChromaDB reset, deletion, or rebuild.
- Existing ChromaDB records were preserved.
- No OCR reruns were performed as part of M6.
- No ingestion reruns were performed as part of M6.
- No alternate retrieval engine was substituted for the Batman runtime retrieval path.
- No coding agents were invoked.
- Existing backup files were retained; none were deleted.

## 8. M7 — Documentation and freeze checklist

M7 is the next milestone. Its purpose is to document the actual state and make an explicit freeze decision. It must not silently convert partial-pass findings into passes.

Recommended M7 sequence:

1. **Create the validation report:** Store this report under `docs/validation/`.
2. **Reconcile milestone status:** Ensure M1–M6 status and evidence are represented consistently in the project documentation.
3. **Update known limitations:** Record M6-01 through M6-09 in the appropriate known-limitations/backlog documents, preserving their open or untested status.
4. **Record evidence references:** Link the M5 and M6 run logs and result files from the report or an evidence index. Keep large runtime logs in their existing `tmp/` location unless the repository's documentation policy says otherwise.
5. **Review governance alignment:** Check that the report does not contradict the accepted ingestion lifecycle and data-governance ADRs. Do not rewrite or amend ADRs merely to record test findings.
6. **Freeze decision:** Freeze only the validated ingestion/retrieval baseline, with the above limitations explicitly carried forward. Do not describe retrieval quality as fully passed.
7. **Closeout:** Record the M7 completion status and the remaining backlog items.

### Suggested M7 exit conditions

- Validation report is stored in the repository.
- M1–M6 status is consistent across the relevant project documents.
- All open limitations are recorded in the backlog/known-limitations location.
- Evidence references are traceable.
- No unresolved discrepancy is hidden by a blanket PASS.
- Freeze scope and exclusions are explicit.

**M7 should not include retrieval tuning, OCR reruns, re-indexing, architecture changes, or UI-to-LLM runtime testing unless separately authorized.** Those are follow-up work items, not documentation-and-freeze activities.

## 9. Final status

**M1–M5:** Complete; M5 runtime pilot PASS.  
**M6:** Complete; PARTIAL PASS.  
**M7:** Pending — documentation, evidence reconciliation, known-limitations update, and controlled freeze decision.

**Overall conclusion:** Batman's ingestion pipeline has passed its authorized end-to-end pilot. The runtime retrieval connection is verified, but semantic retrieval quality and irrelevant-result rejection remain open limitations. The system should not be represented as having fully validated tutoring-grade retrieval until those issues are addressed and separately tested.
