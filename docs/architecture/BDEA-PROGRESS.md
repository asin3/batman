# BDEA — Batman Dual-Environment Architecture
## Progress & Analysis Record

**Status:** WP-01 through WP-06 implementation and validation complete; full ingestion lifecycle validation and remaining follow-up work pending
**Scope:** Establish independent Dev and Production environments
**Repository:** batman_student

---

## 1. Objective

Establish two fully independent Batman environments:

- **Development:** Local-first, supports offline development and end-of-day backup.
- **Production:** Independent data environment, with cloud-hosted deployment as a future direction.

Both environments must have separate:

- Academic knowledge data
- Student data
- Governance data
- Document registry
- Source and processed documents
- OCR and extraction artifacts
- Images, tables and figures
- Semantic chunks
- Vector databases
- Runtime/cache data where applicable

One codebase and repository will be maintained through Git branches:
`develop` and `main`.

Environment-specific configuration must route all data access to the correct environment and prevent cross-environment reads and writes.

## 2. Governance and Constraints

- Preserve ADR-001 Desktop First Architecture.
- Preserve ADR-004 Data Governance.
- Any future cloud-production architecture must be reconciled with the frozen ADRs through an explicit decision; do not silently override them.
- Buy Before Build.
- Inspect Before Modify.
- Keep the architecture simple.
- No implementation before analysis and acceptance criteria are agreed.
- Do not modify, run or test Docling. RapidOCR remains the ingestion priority.
- Do not modify Git state during BDEA analysis.
- Preserve all existing uncommitted changes and user-created files.
- Do not expose credentials or secret values.

## 3. Five-Phase Analysis Status

### Phase 1 — Repository Baseline & Verification

**Status: Analysis complete**

| Step | Result |
|---|---|
| 1.1 Repository structure | Complete |
| 1.2 Existing data folders | Complete |
| 1.3 Development data folders | Complete |
| 1.4 Git branches/remotes | Complete |
| 1.5 Storage/repository layer | Complete |
| 1.6 Hardcoded paths | Complete |
| 1.7 Environment configuration | Complete |
| 1.8 Backup arrangements | Complete |

Key findings:

- Repository root: `batman_student`.
- Existing data roots include `data/`, `scanned/`, `vector_db/` and `vector_db_bad/`.
- No separate `data_dev/` or `vector_db_dev/` was found.
- `src/config/paths.py` defines central `DATA_DIR` and `VECTOR_DB_DIR`.
- Direct data paths also exist in multiple modules; changing only `paths.py` will not establish complete isolation.
- Storage modules include local and Supabase implementations.
- Storage routing is not environment-aware.
- No central `APP_ENV` Development/Production selector was found.
- `backup/` contains code backup files, not a verified data-backup system.
- Four student JSON `.bak` files were found.

Git baseline:

- Local `develop` exists and was three commits ahead of `origin/develop` at inspection.
- Local and remote `main` matched.
- Existing merge-based promotion history was identified.
- Working tree contained modified and untracked files. These must be preserved.
- GitHub branch protection could not be verified because GitHub CLI was not authenticated.

### Phase 2 — Environment Separation

**Status: Analysis complete, with Production runtime caveat**

| Step | Result |
|---|---|
| 2.1 Development folder structure | Complete |
| 2.2 Production runtime verification | Historical evidence found; current status unverified |
| 2.3 Data-folder usage | Complete |
| 2.4 Vector DB usage | Complete |
| 2.5 Environment configuration | Complete |
| 2.6 Cross-environment risks | Complete |

Key findings:

- No independent Development data root exists.
- Candidate local data roots are `data/`, `scanned/` and `vector_db/`.
- Historical documentation identifies a DRONA Streamlit Cloud Production deployment at `drona-one.streamlit.app`.
- Current live Production deployment and its actual data location remain unverified.
- Multiple modules independently instantiate ChromaDB.
- Data access is distributed across multiple modules.
- Direct filesystem reads/writes and hardcoded paths create cross-environment risks.
- No complete environment-specific configuration or isolation mechanism was identified.

**Conclusion:** Environment isolation cannot be achieved by changing only central path constants.

### Phase 3 — Git & Deployment

**Status: Analysis complete, with branch-protection caveat**

| Step | Result |
|---|---|
| 3.1 Verify develop branch | Complete |
| 3.2 Verify main branch | Complete |
| 3.3 Branch protection/promotion workflow | Partially verified |
| 3.4 Deployment mechanism | Inspected; current runtime unverified |

Key findings:

- `develop` and `main` exist locally and remotely.
- Local `develop` was three commits ahead of remote at inspection.
- `main` was aligned with remote.
- A previous merge-based `develop` to `main` promotion pattern exists.
- Branch protection could not be confirmed.
- No active deployment workflow or current Production deployment configuration was verified.
- Repository documentation identifies `streamlit run src/ui/app.py` as the local application launch command.
- Historical Streamlit Cloud deployment evidence exists.

### Phase 4 — Cloud Infrastructure

**Status: Analysis complete — no infrastructure provisioned or modified**

| Step | Result |
|---|---|
| 4.1 Cloud database | Inspected |
| 4.2 Cloud object storage | Inspected |
| 4.3 Production cloud storage | Future direction acknowledged |
| 4.4 Development cloud backup | Existing Supabase integration evaluated |
| 4.5 Access and credentials | Inspected |

Key findings:

- Existing Supabase integration demonstrates object-storage operations for JSON objects.
- No evidence was found of a complete PostgreSQL-backed application data repository.
- Repository data includes source documents, extraction artifacts, chunks, figures/images and vector data.
- Approximate inspected sizes: `data/` 19 GB, `scanned/` 710 MB, `vector_db/` 3.5 MB.
- Existing storage integration may be evaluated for off-site Development backup.
- No backup schedule, retention policy, restore process or encryption design was verified.
- Supabase credentials are loaded through local secrets or Streamlit secrets.
- Environment-specific credential separation was not demonstrated.
- No cloud provider or database product has been selected.

**Scope clarification:** Cloud-hosted Production is a future direction, not current implementation work. The immediate priority is independent Development and Production environments.

### Phase 5 — Backup & Final Validation

**Status: Analysis complete — backup and isolation implementation not verified**

| Step | Result |
|---|---|
| 5.1 Development end-of-day backup | Analysis complete |
| 5.2 Production automated backup | Analysis complete |
| 5.3 Separate-cloud disaster recovery | Analysis complete |
| 5.4 Local encrypted backup | Analysis complete |
| 5.5 Restoration validation | Analysis complete |
| 5.6 Environment isolation | Analysis complete |

#### 5.1 Development backup

- `data/` approximately 19 GB.
- `scanned/` approximately 710 MB.
- `vector_db/` approximately 3.5 MB.
- Existing `backup/` contains code backup files, not a verified data backup.
- Backup scope must preserve source documents, required processed artifacts, student records, governance data, registry and required configuration.
- Decision still required: back up the vector DB or rebuild it from validated artifacts.

#### 5.2 Production backup

- Historical DRONA Production Streamlit Cloud deployment evidence exists.
- Current live status, actual data location, data completeness and backup schedule remain unverified.
- No separate `data_prod/`, `production/` or `prod/` data root was found.
- Do not assume the local `data/` directory is a separate Production dataset.

#### 5.3 Separate-cloud disaster recovery

- No repository references were found for a documented disaster-recovery backup mechanism.
- No documented cross-provider replication, RPO/RTO targets, encryption implementation or key-management process was identified.
- Provider, schedule, retention, encryption and recovery targets remain design decisions.

#### 5.4 Local encrypted backup

- `scanned/Batman.zip` exists and is approximately 372 MB.
- Encryption status and suitability as a backup have not been verified.
- No backup/encryption tool or destination configuration was found in the inspected source files.
- This archive must not be treated as a verified encrypted backup.

#### 5.5 Restoration validation

- Existing recovery references mainly concern application rollback and ingestion recovery.
- No verified end-to-end backup restoration test was identified.
- Acceptance criteria must include restoring into an isolated location, checking file integrity and registry consistency, and verifying application access without touching Production.

#### 5.6 Environment isolation

- No Development/Production selector or independent data roots were identified.
- Multiple direct filesystem paths and independent ChromaDB clients exist.
- All data access paths must be covered by the eventual environment-routing design.
- Isolation is not currently demonstrated.

---

## 4. Consolidated Architecture Gaps

1. No independent Development and Production data roots.
2. No central environment selector.
3. Distributed filesystem paths and data access.
4. Multiple independent vector database initializations.
5. Storage routing is not environment-aware.
6. Environment-specific credentials and access controls are not established.
7. No verified automated Development backup.
8. No verified Production backup schedule.
9. No documented separate-cloud disaster recovery mechanism.
10. No verified local encrypted backup process.
11. No tested end-to-end restoration procedure.
12. No verified cross-environment isolation.
13. Branch protection and current deployment status remain unverified.

## 5. Decisions Still Required Before Implementation

- Confirm the final Development and Production directory roots.
- Confirm the complete data inventory belonging to each environment.
- Define environment-specific configuration and routing.
- Define vector DB separation and rebuild/backup policy.
- Define access controls preventing cross-environment writes.
- Define Development backup frequency and destination.
- Define Production backup frequency and destination.
- Select separate-cloud disaster recovery destination.
- Define encryption and key-management approach.
- Define retention and RPO/RTO targets.
- Define restore-test procedure and acceptance criteria.
- Confirm Git promotion and deployment controls.
- Resolve any required ADR compatibility/update before cloud Production implementation.

## 6. Implementation Status

**WP-01 — Environment Architecture & Directory Design:** Design established and implemented.

**WP-02 — Environment Configuration:** Implemented and validated.

**WP-03 — Environment Path Resolution:** Implemented and technically validated; closed.

**WP-04 — Vector Database Separation:** Implementation complete; configuration and isolation checks validated. Retrieval acceptance remains pending because no independent retrieval test has yet been demonstrated.

WP-04 checks covered environment-specific paths, override containment, embedding configuration, compilation, and read-only verification that the Production ChromaDB remained unchanged. No live indexing or retrieval operation was executed.

No data migration, database rebuild, reset, deletion or copy was performed. No Docling operation was performed. Existing uncommitted changes and user-created files remain preserved. No Git state changes were made.

## 7. Next Work

Completed work packages:
- WP-01 — Environment Architecture & Directory Design.
- WP-02 — Environment Configuration.
- WP-03 — Environment Path Resolution.
- WP-04 — Vector Database Separation.
- WP-05 — Dev Environment Structure & Initialization.
- WP-06 — Dual-Environment BLIC Launch & Isolation.

Remaining work / deferred items:
1. Validate the complete ingestion lifecycle independently in Dev and Production: extraction, chunking, embedding and indexing. RapidOCR remains the priority; Docling remains untouched.
2. Complete the configurable academic hierarchy and Document Identity workstream, including Education Type and dynamic authority/institution labels.
3. Design and validate any Production folder-structure migration in Dev before controlled Production promotion.
4. Define and validate operational backup and restoration procedures for both environments.
5. Review any remaining application paths or workflows not covered by the completed BDEA validations.

Production data and structure remain protected until a separate migration is approved.
## 8. Approved Architecture Decisions

### D-001 — Identical Internal Directory Structure

**Status: APPROVED by Product Owner**

Development and Production shall maintain identical internal directory structures under separate root directories.

Rules:
1. Both environments use the same folder conventions.
2. Each environment has its own independent data.
3. Environment-specific configuration determines the active root.
4. No accidental cross-environment reads or writes are permitted.
5. Data promotion between environments must be explicit and controlled.
6. Existing folder structures should be reused where practical; avoid unnecessary restructuring.

**Rationale:** Consistent structure simplifies application routing, maintenance, backup, restoration and environment isolation.


## WP-01 — Environment Architecture & Directory Design

**Status:** WP-01 through WP-06 implemented and validated; full ingestion execution in both environments remains outside completed validation.

Product Owner decision D-001: Approved.
- Development and Production have identical internal directory structures.
- Each environment owns independent data.
- Environment-specific configuration selects the active root.
- Cross-environment reads and writes are prohibited.
- Data promotion must be explicit and controlled.
- Existing folder conventions should be reused where practical.
- No data movement or restructuring has been performed.

Approved environment roots:
- Production: existing repository root.
- Dev: dev/.

Both environments use config/, data/, vector_db/ and secrets/. Shared src/ and tests/ remain at repository root. Production retains src/config/storage.json as a backward-compatibility exception.

## WP-02 — Environment Configuration

Status: Implemented and validated.

Approved configuration decisions:
- APP_ENV is the single Development/Production selector.
- src/config/paths.py remains the authoritative filesystem path provider.
- All environment-specific paths must resolve beneath the selected environment root.
- Only DEV and PRODUCTION are valid APP_ENV values.
- Storage repositories and vector database access must respect the selected environment.
- Cross-environment fallback and writes are prohibited.
- Existing data remains untouched until a controlled migration is explicitly approved.
- No additional configuration framework will be introduced.

Acceptance criteria:
- One validated environment selector.
- Independent Development and Production data and vector database roots.
- All derived paths remain within the selected root.
- Storage repositories use the selected environment.
- No cross-environment fallback or writes.
- Existing configuration and secrets remain protected.
- Independent environment-resolution tests pass.
- Existing application behavior remains unchanged until migration is authorized.

WP-01 and WP-02 implementation is complete. Existing Production data was not moved or restructured.

## WP-03 — Environment Path Resolution

Status: Implemented and technically validated; closed.

Approved scope:
- Establish one authoritative environment-root resolver.
- Route active application, ingestion, student-data, BLIC and shared ChromaDB paths through it.
- Preserve repository-level paths and document-local vector database purposes.
- Retain BLIC path-containment validation.
- Include active Batman DD dependencies.
- Validate isolation using temporary test directories.
- Reject invalid environment values safely.

Implementation constraints:
- No data movement or deletion.
- No Production data access during Development testing.
- No Docling execution or modification.
- No Git operations or changes.
- Existing data and vector databases remain untouched until migration is separately authorized.

Implementation and validation complete. Isolated scanner write regression passed using a temporary directory.

## WP-04 — Vector Database Separation

**Status: Implementation and isolated validation complete.**

Approved scope:
- Route active shared ChromaDB clients through the environment-aware VECTOR_DB_DIR.
- Ensure ingestion and Batman retrieval use the same selected environment database.
- Keep collection and embedding configuration consistent.
- Preserve document-local knowledge databases beneath the selected environment data root.
- Isolate tests using temporary databases.
- Preserve vector_db_bad/ unchanged; its history remains unknown.
- Do not move, copy, rebuild, delete or migrate existing databases as part of WP-04.

Acceptance criteria:
- Development and Production have independent shared vector databases.
- Active ingestion and retrieval use the selected environment database.
- Collection and embedding configuration are consistent.
- Document-local databases remain separate and environment-specific.
- No active application client uses a hardcoded ./vector_db path.
- Tests cannot write to Development or Production databases.
- Invalid environment selection fails safely.
- Existing databases remain unchanged until migration is separately approved.
- Independent isolation and retrieval tests pass.

Implementation and configuration/isolation validation complete. Live retrieval acceptance has not yet been demonstrated. Production ChromaDB was verified read-only and remained unchanged.

## WP-05 — Dev Environment Structure & Initialization

**Status: Implementation and validation complete.**

**Approved scope:**
1. Create independent Dev directory structure.
2. Initialize required empty registries and runtime directories.
3. Provide minimum valid static configuration.
4. Establish separate Dev secrets/configuration locations.
5. Initialize independent empty ChromaDB.
6. Ensure application startup uses Dev resources without accessing Production data.
7. Verify Dev user registration, approval and empty student workspace creation.
8. Verify Production files, databases and credentials remain untouched.

**Explicit exclusions:** No realistic test datasets, Production data migration, PDF copying, OCR execution, Docling work, Production restructuring, deployment or cloud provisioning.

**Acceptance criteria:** WP05-AC01 through WP05-AC10 approved.

**Environment terminology:** Existing environment is Production. New independent environment is Dev.

**Structural parity governance:** Approved structural changes introduced in Dev must be documented, validated and promoted to Production through controlled change management. No ad hoc Production structural changes. Dev data and credentials are never promoted to Production.

**Implementation and validation:** Complete.



**Completion evidence:**
- Seven Dev directories and three initial configuration/registry files created.
- Dev taxonomy copied independently from the approved Production baseline.
- Dev storage configured for local storage; Dev registry initialized empty.
- Dev ChromaDB initialized independently with zero collections.
- Dev paths, taxonomy loading and local storage routing validated.
- User lifecycle tested under APP_ENV=DEV using temporary storage: registration as PENDING, authorization denial, admin approval, student ID assignment and creation of four empty workspace JSON files.
- Persistent Dev user data remained unchanged during the isolated test.
- Production configuration, registry and ChromaDB remained present; no Production data migration or restructuring performed.
## Confirmed Architecture Decision — Dev / Production and School Hierarchy

- Existing running environment remains Production (Prod).
- New independent environment is Development (Dev).
- No third Test environment is included in current BDEA scope.
- WP-05 is Development Environment Structure & Initialization.
- Dev is the implementation and validation environment.
- Production remains unchanged during Dev implementation and validation.

### Academic Hierarchy — Board to School

- Replace the Board-based top-level academic folder hierarchy with School as the top-level classification.
- Board, Class, Subject and Source Category remain configurable academic attributes.
- Taxonomy must be configurable rather than restricted to hardcoded Board values.
- Document identity must be automated and maintained in the permanent document_registry.json.
- Scanner hierarchy must support configurable values and handle unknown values explicitly.
- Preserve existing document identities and metadata; no unapproved data migration or deletion.

### Change Promotion Governance

- Implement and validate approved structural changes in Dev first.
- Promote validated code, folder structures and configuration schemas to Production through controlled change management.
- Keep environment-specific data, vector databases, user records and secrets independent.
- No ad hoc structural changes directly in Production.

**Implementation status:** Decisions recorded; implementation not started.


## WP-06 — Dual-Environment BLIC Launch & Isolation

**Status: Complete — 12/12 final validation checks passed.**

Scope and validation evidence:
1. BLIC launched independently in Dev and Production using the FastAPI application and Uvicorn.
2. Both instances ran simultaneously: Dev on port 8502; Production on port 8501.
3. Dev and Production resource paths were verified inside their respective environment roots.
4. Both live health endpoints reported the correct APP_ENV.
5. A PDF was uploaded through Dev BLIC and saved under `dev/data/`.
6. Dev registry recorded the upload as DOC000001 with status RAW.
7. Production retained its original DOC000073 record with status OCR_DONE.
8. Dev and Production source PDFs were confirmed as separate files with matching sizes.
9. Dev and Production ChromaDB files were confirmed physically separate.
10. Production source and registry were preserved.

The BLIC environment stamp was implemented:
- Backend `/api/health` now reports the APP_ENV value.
- Frontend displays an amber DEV or red PRODUCTION stamp.
- Both running instances displayed their correct environment after restart and browser refresh.

Files modified for the environment stamp:
- `src/ui/blic/app.py`
- `src/ui/blic/static/index.html`
- `src/ui/blic/static/styles.css`
- `src/ui/blic/static/app.js`

Backups created:
- `src/ui/blic/app.py.backup_bdea_env_stamp_20261227_231410`
- `src/ui/blic/static/index.html.backup_bdea_env_stamp_20261227_231410`
- `src/ui/blic/static/styles.css.backup_bdea_env_stamp_20261227_231410`
- `src/ui/blic/static/app.js.backup_bdea_env_stamp_20261227_231410`

**Validation exclusions:** Ram Baan, OCR, chunking, embedding and indexing were not executed. Full ingestion pipeline execution in both environments remains unvalidated.

---

## WP-04–WP-06 Completion Record

**Updated:** 2026-12-27

### WP-04 — Vector Database Separation
**Status: COMPLETE — validated.**
- Shared ChromaDB paths separated by environment.
- Central embedding configuration unified.
- Document-local database paths made environment-aware.
- Isolated retrieval and environment-path checks passed.
- Production ChromaDB baseline preserved; no migration, rebuild, reset or deletion.
- Actual model-based semantic retrieval quality was not tested.

### WP-05 — Dev Environment Structure & Initialization
**Status: COMPLETE — validated.**
- Independent Dev config, data, runtime, student, user, secrets and vector database structure created.
- Dev taxonomy and storage configuration initialized independently.
- Empty Dev ChromaDB initialized and verified.
- User registration, pending approval, admin approval and student workspace lifecycle tested using isolated temporary data.
- Production resources remained untouched.

### WP-06 — Dual-Environment BLIC Launch & Isolation
**Status: COMPLETE — 12/12 final checks passed.**
- BLIC launched independently in Dev and Production.
- Environment stamps added to backend and frontend.
- UI displays distinct DEV and PRODUCTION environment badges.
- Dev document upload registered independently as DOC000001 with RAW status.
- Production document record and source preserved.
- Dev and Production source files and ChromaDB files verified physically separate.
- Ram Baan and the full ingestion pipeline were not executed.

**BLIC environment-stamp backup files:**
- `src/ui/blic/app.py.backup_bdea_env_stamp_20261227_231410`
- `src/ui/blic/static/index.html.backup_bdea_env_stamp_20261227_231410`
- `src/ui/blic/static/styles.css.backup_bdea_env_stamp_20261227_231410`
- `src/ui/blic/static/app.js.backup_bdea_env_stamp_20261227_231410`

### Remaining Work
1. Validate the complete ingestion lifecycle independently in Dev and Production, prioritizing RapidOCR: extraction, chunking, embedding and indexing.
2. Complete configurable academic hierarchy and Document Identity work.
3. Analyze and validate the Production folder-structure migration in Dev before any controlled Production promotion.
4. Define and validate operational backup and restoration procedures.
5. Review remaining application paths and workflows not covered by the completed work packages.

**Governance:** Production data and credentials remain isolated. No Docling execution or modification. Structural changes must be validated in Dev before controlled Production promotion.
