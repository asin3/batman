Batman-DD Product 1.0

Known Limitations

1. Sidebar collapse is disabled due to Streamlit UI behavior.
2. Browser refresh requires Google account selection again.
3. Google login button may briefly appear during initial authentication.
4. Admin approval is currently performed by editing profile.json.
5. Single-user local deployment; no centralized database.

---

## Knowledge Ingestion & Retrieval — M1–M6 Validation

**Overall status: PARTIAL PASS.** The M1–M6 validation report is available at `docs/validations/M1-M6-Ingestion-Retrieval-Validation-Report.md`.

### Verified

- M1–M4 ingestion stages are implemented.
- M5 targeted end-to-end ingestion pilot for DOC000098 completed successfully: 19 pages processed, 57 chunks generated and indexed, with no failures or skips.
- Existing ChromaDB records were preserved during the pilot; no unexpected records or duplicates were found.
- Runtime retrieval connects to the same ChromaDB path and `icse_class10` collection used by the indexer.
- M6 confirmed retrieval execution and source metadata attribution.

### Open limitations and validation gaps

| ID | Limitation / gap | Status |
|---|---|---|
| M6-01 | Semantic relevance is inconsistent; some queries return headings or indirect content instead of direct answers. | Open |
| M6-02 | Ranking is weak; a repeated heading chunk can outrank more useful explanatory content. | Open |
| M6-03 | OCR damage affects mathematical content and formula notation. | Open |
| M6-04 | Worked-example retrieval is weak. | Open |
| M6-05 | Application-question retrieval is weak. | Open |
| M6-06 | No effective irrelevant-result rejection was demonstrated; an unrelated photosynthesis query returned nervous-system content. | Open |
| M6-07 | Runtime top-K is 2; broader retrieval coverage has not been validated. | Unassessed |
| M6-08 | DOC000097 cross-document test used a weak seed chunk, limiting the strength of that validation. | Validation limitation |
| M6-09 | Full UI → intent classifier → LLM runtime answer flow was not tested. | Not tested |

These findings document validation results; they do not authorize retrieval tuning, OCR reruns, re-indexing, or architecture changes.
