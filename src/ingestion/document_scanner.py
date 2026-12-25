"""
Batman Student — Document Scanner

Purpose:
Discover academic PDF documents and register them using the
authoritative configurable taxonomy.

Governed By:
ADR-007 Knowledge Ingestion Lifecycle

Reads:
- data/Board/
- data/document_registry.json
- config/taxonomy.json

Writes:
- data/document_registry.json
- metadata.json inside each valid source folder

Safety:
- Does not create or restructure folders.
- Does not move or delete documents.
- Does not register invalid taxonomy paths.
- Preserves existing registry records.
"""

import json
from pathlib import Path

from src.ingestion.taxonomy_loader import load_taxonomy


# ---------------------------------------------------------
# CONFIGURATION
# ---------------------------------------------------------

DATA_FOLDER = Path("data")
SOURCE_FOLDER_NAME = "source"

IGNORE_FOLDERS = {
    "archive",
    "generated",
    "staging",
    "reports",
    "output",
    "__pycache__",
}


# ---------------------------------------------------------
# TAXONOMY HELPERS
# ---------------------------------------------------------

def _is_operational_path(path_parts):
    """Return True if any path component is operational."""

    return any(
        part.lower() in IGNORE_FOLDERS
        for part in path_parts
    )


def _validate_source_folder(source_folder, board_root, taxonomy):
    """
    Validate the exact academic hierarchy:

    Board/<board>/<class>/<subject>/<category>/source
    """

    relative_parts = source_folder.relative_to(board_root).parts

    if len(relative_parts) != 5:
        print(f"[SKIP] Invalid hierarchy: {source_folder}")
        return None

    if relative_parts[-1].lower() != SOURCE_FOLDER_NAME:
        return None

    if _is_operational_path(relative_parts):
        return None

    board, grade, subject, source_category, _ = relative_parts

    board = board.lower()
    grade = grade.lower()
    subject = subject.lower()
    source_category = source_category.lower()

    boards = taxonomy["boards"]

    if board not in boards:
        print(f"[SKIP] Unknown Board '{board}': {source_folder}")
        return None

    board_config = boards[board]

    if grade not in board_config["classes"]:
        print(f"[SKIP] Unknown Class '{grade}': {source_folder}")
        return None

    if subject not in board_config["subjects"]:
        print(f"[SKIP] Unknown Subject '{subject}': {source_folder}")
        return None

    if source_category not in taxonomy["source_categories"]:
        print(
            f"[SKIP] Unknown Source Category "
            f"'{source_category}': {source_folder}"
        )
        return None

    return {
        "board": board.upper(),
        "grade": (
            grade[5:]
            if grade.startswith("class")
            else grade
        ),
        "subject": subject.title(),
        "source_type": source_category,
    }


# ---------------------------------------------------------
# PDF DISCOVERY
# ---------------------------------------------------------

def _discover_pdfs(source_folder):
    """Discover PDFs recursively, excluding operational directories."""

    pdf_files = []

    for path in sorted(source_folder.rglob("*")):

        if not path.is_file():
            continue

        relative_parts = path.relative_to(source_folder).parts

        if _is_operational_path(relative_parts):
            continue

        if path.suffix.lower() == ".pdf":
            pdf_files.append(path)

    return pdf_files


# ---------------------------------------------------------
# SCANNER SERVICE
# ---------------------------------------------------------

def scan_documents(data_folder=DATA_FOLDER, source_folder=None):
    """
    Scan valid academic PDF locations.

    Existing registry records remain unchanged.
    New documents are registered as RAW.

    Returns:
        list: Complete document registry.
    """

    data_folder = Path(data_folder)
    registry_file = data_folder / "document_registry.json"
    board_root = data_folder / "Board"

    # Load and validate taxonomy once.
    taxonomy = load_taxonomy()

    # Load existing registry.
    if registry_file.exists():
        registry = json.loads(
            registry_file.read_text(encoding="utf-8")
        )
    else:
        registry = []

    registry_by_path = {}
    highest_id = 0

    for record in registry:

        registry_by_path[record["path"]] = record

        try:
            document_number = int(
                record["document_id"].replace("DOC", "")
            )
            highest_id = max(highest_id, document_number)

        except (ValueError, TypeError, AttributeError):
            pass

    next_id = highest_id + 1

    if not board_root.is_dir():
        print(f"[WARNING] Board directory not found: {board_root}")
        return registry

    registered_new = 0
    skipped_existing = 0

    # Discover source directories globally by default.
    # BLIC may optionally restrict scanning to one validated source folder.
    if source_folder is None:
        source_folders = sorted(
            path
            for path in board_root.rglob(SOURCE_FOLDER_NAME)
            if path.is_dir()
        )
    else:
        board_root_resolved = board_root.resolve()
        target_source = Path(source_folder).resolve()

        if not target_source.is_relative_to(board_root_resolved):
            raise ValueError(
                f"Target source folder is outside Board/: {target_source}"
            )

        if not target_source.is_dir():
            raise ValueError(
                f"Target source folder does not exist: {target_source}"
            )

        target_metadata = _validate_source_folder(
            target_source,
            board_root_resolved,
            taxonomy,
        )

        if target_metadata is None:
            raise ValueError(
                f"Invalid taxonomy source folder: {target_source}"
            )

        # Keep the path relative to data_folder for existing registry logic.
        target_relative = target_source.relative_to(board_root_resolved)
        source_folders = [board_root / target_relative]

    for source_folder in source_folders:

        relative_source = source_folder.relative_to(board_root)

        if _is_operational_path(relative_source.parts):
            continue

        metadata_values = _validate_source_folder(
            source_folder,
            board_root,
            taxonomy,
        )

        if metadata_values is None:
            continue

        folder_metadata = []

        for pdf_file in _discover_pdfs(source_folder):

            relative_path = str(
                pdf_file.relative_to(data_folder)
            ).replace("\\", "/")

            # Existing records are preserved without modification.
            if relative_path in registry_by_path:

                record = registry_by_path[relative_path]
                skipped_existing += 1

            else:

                record = {
                    "document_id": f"DOC{next_id:06d}",
                    "file": pdf_file.name,
                    "path": relative_path,
                    "board": metadata_values["board"],
                    "grade": metadata_values["grade"],
                    "subject": metadata_values["subject"],
                    "source_type": metadata_values["source_type"],
                    "status": "RAW",
                }

                registry.append(record)
                registry_by_path[relative_path] = record

                next_id += 1
                registered_new += 1

            folder_metadata.append(record)

        # Preserve existing scanner behaviour:
        # metadata.json reflects PDFs discovered in this source folder.
        metadata_file = source_folder / "metadata.json"

        metadata_file.write_text(
            json.dumps(folder_metadata, indent=4),
            encoding="utf-8",
        )

    # Preserve existing registry sorting behaviour.
    registry.sort(key=lambda x: x["document_id"])

    registry_file.write_text(
        json.dumps(registry, indent=4),
        encoding="utf-8",
    )

    print(f"[SCANNER] Existing records encountered: {skipped_existing}")
    print(f"[SCANNER] New documents registered: {registered_new}")

    return registry


# ---------------------------------------------------------
# STANDALONE EXECUTION
# ---------------------------------------------------------

def main():

    registry = scan_documents()

    print()
    print("=" * 60)
    print("DOCUMENT SCAN COMPLETE")
    print("=" * 60)
    print(f"Registered Documents : {len(registry)}")
    print(f"Registry File        : {DATA_FOLDER / 'document_registry.json'}")
    print("=" * 60)


if __name__ == "__main__":
    main()
