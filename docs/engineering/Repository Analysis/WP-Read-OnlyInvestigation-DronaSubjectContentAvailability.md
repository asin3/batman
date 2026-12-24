Aegis — Read-Only Investigation: Drona Subject Content Availability

Context:
DRONA is now the merged production application containing the original learning workspaces:
Physics, Chemistry, Maths, Biology.

Before defining any new requirement or implementation, I need to know what subject content is actually available in the current Vector DB.

TASK — POINT A ONLY

Perform a READ-ONLY probe of the current DRONA repository and its configured Vector DB/storage architecture.

Determine, subject-wise:

1. Physics — what documents/chunks/content exist?
2. Chemistry — what documents/chunks/content exist?
3. Maths — what documents/chunks/content exist?
4. Biology — what documents/chunks/content exist?

Also determine:
- What vector store/database is currently configured.
- What metadata identifies the subject, if any.
- Approximate document/chunk counts by subject, if safely determinable.
- Whether the existing retrieval layer can currently filter/retrieve by subject.

IMPORTANT:
- Do NOT modify source code.
- Do NOT modify Vector DB data.
- Do NOT upload/delete/reindex anything.
- Do NOT change configuration or secrets.
- Do NOT propose or implement the subject-wise prompt/guard yet.
- This is discovery only.

Use the minimum investigation necessary. Prefer repository/code inspection and safe read-only queries.

REPORT:
Save the findings to:

/media/amit/Phoebus/batman_student/docs/engineering/2026-08-29_drona_subject_content_probe.md

The report should clearly separate:
- CONFIRMED FACTS
- UNKNOWN / NOT VERIFIABLE
- SUBJECT-WISE CONTENT STATUS
- RETRIEVAL/SUBJECT-METADATA STATUS
- CONCLUSION

Stop after the report is saved. And be meindful of Tokens management, its also important along with the task.
