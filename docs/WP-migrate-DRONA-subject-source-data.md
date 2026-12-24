Task: Establish and migrate DRONA's subject-source data hierarchy to its canonical location.

BACKGROUND

The current DRONA repository contains subject source material under:

data/class10/

The agreed canonical hierarchy is:

data/
└── Board/
    └── icse/
        └── class10/
            ├── physics/
            ├── chemistry/
            ├── maths/
            ├── biology/
            └── curriculum/

This decision is being made BEFORE further subject-document ingestion/indexing so that future Vector DB work uses the correct source hierarchy.

The recent read-only subject-content probe established:

- Physics: 41 registered documents; currently not indexed.
- Chemistry: 11 registered documents; currently not indexed.
- Biology: 23 registered documents; only DOC000013 is currently indexed (51 chunks).
- Maths: no registered content; folder is currently only a skeleton.
- Active Vector DB is separate under vector_db/ and must NOT be moved as part of this task.

BRANCH / CHANGE ISOLATION

Perform this migration in a dedicated change branch created from the current approved baseline branch.

Do not make these changes directly on develop or main.

Use the repository's established agent/change-branch naming convention and report the branch name and base commit in the migration report.

Do not merge or push the change into develop/main as part of this task. The branch and changes must remain available for subsequent review and approval.

TASK

Perform the minimum required engineering/governance work to migrate the existing source-data hierarchy from:

data/class10/

to:

data/Board/icse/class10/

while preserving all existing source files and their contents.

Before making changes:

1. Inspect the repository for all references to the current data/class10 path.
2. Identify which references must be updated because of the migration.
3. Identify any existing staging/metadata/registry paths affected by the move.
4. Do not assume that every possible subject/category directory should be created if no corresponding source material exists.

MIGRATION REQUIREMENTS

- Preserve existing files and directory contents.
- Move existing subject source material into the new canonical hierarchy.
- Preserve the existing subject/category organization where applicable.
- Update document registry/path references affected by the migration.
- Update application/ingestion/configuration references only where required by the physical move.
- Ensure no stale references to the old source hierarchy remain where they would break functionality.
- Do NOT move the Vector DB.
- Do NOT re-index or regenerate embeddings.
- Do NOT modify Vector DB contents.
- Do NOT process the scanned books.
- Do NOT add new documents.
- Do NOT modify authentication, UI, retrieval logic, or unrelated application code.
- Do NOT make architectural changes beyond this folder/path migration.

IMPORTANT

This is a structural source-data migration only.

The existing Biology Vector DB remains untouched.

The purpose is to establish the canonical filesystem structure BEFORE the next ingestion/indexing activity.

VALIDATION

After migration:

- Verify all existing source files are present at the new locations.
- Verify document registry/path references.
- Search for stale references to data/class10/ that would cause runtime or ingestion problems.
- Verify Python/application compilation if relevant to changed references.
- Verify Git status and provide an exact summary of changed/moved files.
- Do not commit or push unless the existing HCA workflow explicitly requires it; report the appropriate next governance action instead.

DELIVERABLE

Produce a concise migration report containing at "/media/amit/Phoebus/batman_student/docs/engineering/WP-migrate-DRONA-subject-source-data-Report.md":

1. Previous structure
2. New structure
3. Files/directories moved
4. References updated
5. References intentionally left unchanged
6. Validation performed
7. Any issues discovered
8. Recommended next step

This task must not begin Vector DB ingestion.

Stop after the migration and validation report is complete.
