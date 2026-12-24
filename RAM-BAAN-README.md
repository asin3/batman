# Ram Baan executable — initial integration build

## Placement
Copy `src/ingestion/ram_baan.py` into the same path in the Batman Student repository.

## Commands (run from repository root)
Preview:
```bash
.venv312/bin/python -m src.ingestion.ram_baan
```

Execute all pending documents:
```bash
.venv312/bin/python -m src.ingestion.ram_baan --run
```

Execute one document:
```bash
.venv312/bin/python -m src.ingestion.ram_baan --run --document-id DOC000098
```

## Safety behavior
- RapidOCR is hard-wired; no Docling option is exposed.
- Preview mode does not run the scanner or modify registry/source files.
- Execution runs the existing scanner first.
- Each selected document is handed to the existing pipeline individually.
- Existing INDEXED/ACTIVE records are skipped only when chunks and ChromaDB IDs/content/metadata verify.
- Run reports are saved under repository-root `tmp/`.

## Important implementation boundary
This is the first executable integration build, not a claim that every CPS acceptance criterion is complete.
The existing pipeline still uses the compatibility status `EXTRACTED` between extraction and indexing, and the existing Chunk Builder does not populate all ADR-007 metadata fields (notably Chapter and Topic). The executable records these limitations in every run report rather than silently inventing values or modifying frozen governance.
Full CPS acceptance requires the remaining pipeline/lifecycle and chunk-contract changes plus scenario tests against the live repository.
