"""
Batman Student — Document Scanner

Purpose:
Discover academic PDF documents and register them.

Governed By:
ADR-007 Knowledge Ingestion Lifecycle

Reads:
- data/

Writes:
- data/document_registry.json
- metadata.json inside each source folder
"""

import json
from pathlib import Path

# ---------------------------------------------------------
# CONFIGURATION
# ---------------------------------------------------------

DATA_FOLDER = Path("data")
REGISTRY_FILE = DATA_FOLDER / "document_registry.json"
SOURCE_FOLDER_NAME = "source"

IGNORE_FOLDERS = {
    "archive",
    "generated",
    "staging",
    "__pycache__",
}

VALID_SUBJECTS = {
    "physics",
    "chemistry",
    "biology",
    "maths",
}

VALID_SOURCE_TYPES = {
    "textbook",
    "notes",
    "pyq",
    "question_bank",
    "references",
    "samplesolvedpapers",
}


# ---------------------------------------------------------
# SCANNER SERVICE
# ---------------------------------------------------------

def scan_documents(data_folder=DATA_FOLDER):
    """Scan academic PDFs, update metadata and save registry."""

    data_folder = Path(data_folder)
    registry_file = data_folder / "document_registry.json"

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
            highest_id = max(
                highest_id,
                int(record["document_id"].replace("DOC", ""))
            )
        except Exception:
            pass

    next_id = highest_id + 1

    for source_folder in sorted(
        data_folder.rglob(SOURCE_FOLDER_NAME)
    ):
        if any(
            part.lower() in IGNORE_FOLDERS
            for part in source_folder.parts
        ):
            continue

        folder_metadata = []

        for pdf_file in sorted(source_folder.glob("*.pdf")):
            relative_path = str(
                pdf_file.relative_to(data_folder)
            ).replace("\\", "/")

            parts = [part.lower() for part in pdf_file.parts]

            board = "ICSE"
            for part in parts:
                if part.upper() in {"ICSE", "CBSE", "STATE"}:
                    board = part.upper()

            grade = ""
            for part in parts:
                if part.startswith("class"):
                    grade = part.replace("class", "")

            subject = ""
            for part in parts:
                if part in VALID_SUBJECTS:
                    subject = part.title()

            source_type = ""
            for part in parts:
                if part in VALID_SOURCE_TYPES:
                    source_type = part

            if relative_path in registry_by_path:
                record = registry_by_path[relative_path]
                record["board"] = board
                record["grade"] = grade
                record["subject"] = subject
                record["source_type"] = source_type
            else:
                record = {
                    "document_id": f"DOC{next_id:06d}",
                    "file": pdf_file.name,
                    "path": relative_path,
                    "board": board,
                    "grade": grade,
                    "subject": subject,
                    "source_type": source_type,
                    "status": "RAW",
                }

                registry.append(record)
                registry_by_path[relative_path] = record
                next_id += 1

            folder_metadata.append(record)

        metadata_file = source_folder / "metadata.json"
        metadata_file.write_text(
            json.dumps(folder_metadata, indent=4),
            encoding="utf-8",
        )

    registry.sort(key=lambda x: x["document_id"])

    registry_file.write_text(
        json.dumps(registry, indent=4),
        encoding="utf-8",
    )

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
