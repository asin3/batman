# Batman Student --- Document Folder & Naming Conventions

**Document type:** Repository convention / ingestion governance\
**Status:** Draft for review\
**Scope:** Source-document folder hierarchy, naming, operational folders
and migration rules\
**Applies to:** Batman Student document ingestion and Ram Baan\
**Proposed canonical root:** `data/Board/`

------------------------------------------------------------------------

## 1. Purpose

This document defines one consistent folder and naming convention for
academic source documents used by Batman Student.

The objectives are to:

-   Make document locations predictable.
-   Allow the scanner to derive document classification from the folder
    hierarchy.
-   Support new Boards, Classes, Subjects and Source Categories without
    changing scanner code.
-   Keep original source documents separate from generated processing
    artifacts.
-   Prevent duplicate or inconsistent folder names.
-   Preserve existing document identities and processing history when
    folders are corrected.

These conventions are intended to become the repository standard after
review and approval.

## 2. Canonical hierarchy

The standard source-document hierarchy is:

``` text
data/
└── Board/
    └── <board_slug>/
        └── class<class_number>/
            └── <subject_slug>/
                └── <source_category_slug>/
                    ├── source/
                    │   ├── document-1.pdf
                    │   ├── document-2.pdf
                    │   └── metadata.json
                    ├── staging/
                    ├── archive/
                    ├── generated/
                    └── reports/
```

Example:

``` text
data/Board/icse/class10/physics/textbook/source/
data/Board/icse/class10/physics/pyq/source/
data/Board/cbse/class12/biology/notes/source/
data/Board/state/class8/mathematics/textbook/source/
```

The canonical hierarchy is:

**Board → Class → Subject → Source Category → source**

The folder names shown above are examples, not a closed list of allowed
taxonomy values.

## 3. Naming conventions

All hierarchy folder names must use lowercase, filesystem-safe slugs.

  -----------------------------------------------------------------------
  Element                 Rule                    Examples
  ----------------------- ----------------------- -----------------------
  Root                    Fixed directory name    `Board`

  Board                   Lowercase slug          `icse`, `cbse`, `state`

  Class                   `class` followed by     `class10`, `class12`
                          class identifier        

  Subject                 Lowercase slug          `physics`, `biology`,
                                                  `mathematics`

  Source Category         Lowercase slug          `textbook`, `pyq`,
                                                  `samplesolvedpapers`

  Source directory        Exact lowercase name    `source`
  -----------------------------------------------------------------------

### 3.1 Slug rules

-   Use lowercase letters and digits.
-   Use underscores only where a multiword slug needs a separator.
-   Do not use spaces in hierarchy folder names.
-   Do not use mixed-case folder names.
-   Do not create a second folder when a case-insensitive or normalized
    equivalent already exists.
-   Display labels may be human-readable; folder slugs remain
    normalized.

Examples:

  Display label          Canonical folder slug
  ---------------------- -----------------------
  Sample Solved Papers   `samplesolvedpapers`
  Question Bank          `question_bank`
  Mathematics            `mathematics`
  Computer Science       `computer_science`

A configured taxonomy entry should store both its display label and its
canonical slug.

## 4. Source PDF placement

**Every ingestible source PDF must be placed directly inside a directory
named `source/`.**

Correct:

``` text
physics/textbook/source/physics_textbook1.pdf
biology/samplesolvedpapers/source/biology_sq1.pdf
chemistry/pyq/source/chemistry_pyq1.pdf
```

Incorrect:

``` text
chemistry/samplesolvedpapers/chemistry_sq1.pdf
physics/textbook/physics_textbook1.pdf
```

The scanner's source-discovery rule should be based on the canonical
`source/` directory, not on PDFs placed arbitrarily elsewhere.

PDFs must not be placed in `staging/`, `archive/`, `generated/` or
`reports/` as new source inputs.

## 5. Operational directories

Operational directories are not Board, Class, Subject or Source Category
values.

  -----------------------------------------------------------------------
  Directory               Purpose                 Scanner treatment
  ----------------------- ----------------------- -----------------------
  `source/`               Original documents      Scan direct PDF
                          awaiting or undergoing  children
                          ingestion               

  `staging/`              Intermediate            Never scan as source
                          extraction, OCR, chunk  
                          and artifact output     

  `archive/`              Retired or superseded   Never scan as new
                          source documents        source

  `generated/`            Generated material and  Never scan as source
                          derived outputs         

  `reports/`              Reports and review      Never scan as source
                          outputs                 

  `output/`               Workflow-specific       Never scan as source
                          generated output        
  -----------------------------------------------------------------------

These names are reserved operational directory names. They must not be
accepted as taxonomy values at the same hierarchy level.

Operational directories should be created only where the relevant
workflow needs them; every source category does not need every
operational directory in advance.

## 6. Question Bank subcategories

Question Bank may contain a second-level classification such as MCQ,
Numerical, Exercise or PYQ.

Proposed convention:

``` text
<subject>/
└── question_bank/
    ├── mcq/
    │   └── source/
    ├── numerical/
    │   └── source/
    ├── exercise/
    │   └── source/
    └── pyq/
        └── source/
```

The parent Source Category remains `question_bank`. The optional child
classification is a separate subcategory and should be represented
explicitly in metadata if the ingestion model needs it.

A subcategory must not be mistaken for a new top-level Source Category.

This convention needs to be checked against the current Question Bank
data and metadata before migration.

## 7. Configurable taxonomy

Boards, Subjects and Source Categories must not be permanently
hard-coded in the scanner.

The intended design is a controlled, user-extensible taxonomy:

-   Existing values are presented for selection.
-   An authorized user can add a new value.
-   A new value receives a display label and normalized slug.
-   Normalized duplicates are rejected.
-   Reserved operational directory names are rejected as taxonomy
    values.
-   The scanner reads the configured taxonomy rather than maintaining
    its own lists.
-   Unknown folder values must not silently default to ICSE or become
    empty strings.

Class values should follow the same controlled approach while retaining
the `class<class_number>` folder format.

The exact configuration file format, schema, authorization and
validation behaviour will be decided in the taxonomy design step. This
document does not prescribe an implementation file or database yet.

## 8. Curriculum special case

The current repository contains:

``` text
data/Board/icse/class10/curriculum/Source/
data/Board/icse/class10/curriculum/output/
```

Curriculum is currently outside the standard Subject → Source Category
hierarchy and uses a capitalized `Source` directory.

For now:

-   Do not silently classify `curriculum` as a Subject.
-   Do not silently move its files into a Subject folder.
-   Treat Curriculum as a separate content type pending an explicit
    design decision.
-   If retained, normalize directory naming to lowercase `source` only
    through a reviewed migration that also updates affected metadata and
    paths.

## 9. Metadata and document identity

Folder correction must not create new document identities for existing
documents.

The current registry uses a list of records with fields including:

-   `document_id`
-   `file`
-   `path`
-   `board`
-   `grade`
-   `subject`
-   `source_type`
-   `status`
-   `processing`

Migration requirements:

1.  Preserve each existing `document_id`.
2.  Preserve processing status, including `INDEXED` and `ACTIVE`.
3.  Preserve processing history and artifact references unless a
    separately approved migration updates them.
4.  Update the registry `path` when a source document is moved.
5.  Keep Board, Class, Subject and Source Category metadata consistent
    with the canonical folder hierarchy.
6.  Do not overwrite existing metadata blindly.
7.  Detect duplicate paths, duplicate document identities and filename
    collisions before applying changes.
8.  Keep folder-level `metadata.json` consistent with the central
    registry.

The exact metadata schema and update procedure remain subject to Step 3
analysis.

## 10. Scanner expectations arising from these conventions

The scanner should ultimately:

-   Discover only PDFs directly inside valid `source/` directories.
-   Derive Board, Class, Subject and Source Category from the canonical
    hierarchy.
-   Resolve taxonomy values through configuration.
-   Reject or report invalid and unknown hierarchy values; never
    silently default them.
-   Ignore operational directories as source locations.
-   Avoid registering PDFs from `archive/`, `staging/`, `generated/` or
    `reports/`.
-   Preserve existing document IDs and processing state.
-   Report inconsistent legacy locations for correction.
-   Write registry and metadata files safely so interrupted writes do
    not leave partial JSON.

These are target behaviours, not a claim about the current scanner
implementation.

## 11. Existing repository exceptions identified

The current inventory has identified at least these cases for later
review:

1.  Chemistry Sample Solved Papers PDFs are directly under
    `chemistry/samplesolvedpapers/` rather than
    `chemistry/samplesolvedpapers/source/`.
2.  Curriculum uses `curriculum/Source/`, outside the standard Subject →
    Source Category hierarchy.
3.  Some category folders contain `source/metadata.json` but no PDFs.
4.  Some categories and operational directories exist without source
    content.

The migration inventory must identify all exceptions, not just these
examples.

## 12. Migration policy

Existing folders and files must not be bulk-moved until the inventory
and metadata impact are understood.

The migration process must have:

1.  A complete inventory of source PDFs and their current paths.
2.  A proposed old-path → new-path mapping.
3.  Collision and duplicate checks.
4.  A metadata and registry impact report.
5.  A dry-run mode that makes no changes.
6.  A reviewed execution mode.
7.  Post-migration checks for file counts, hashes, metadata, registry
    paths and document IDs.
8.  A recovery/rollback plan.

The intended user experience is one controlled migration execution after
the dry-run has been reviewed. "One command" must not mean skipping
validation or rollback safeguards.

## 13. Out of scope

This convention does not authorize changes to:

-   RapidOCR extraction behaviour.
-   Chunk Builder logic.
-   Vector Indexer logic.
-   Pipeline Runner execution behaviour.
-   Ram Baan processing orchestration.
-   Student-facing DRONA functionality.

Any direct dependency discovered during analysis must be documented
before scope is expanded.

## 14. Approval status

**Current status: Draft for review.**

The folder hierarchy and naming rules must be reviewed and approved
before they become the repository's authoritative convention.

After approval, the next work is to complete metadata analysis, define
the configurable taxonomy, inventory all legacy path exceptions, and
prepare a validated migration plan.

No existing source files or registry records should be changed solely on
the basis of this draft.
