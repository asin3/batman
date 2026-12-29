"""
Batman Student — Configurable Academic Document Scanner.

Supports five Education Types while preserving legacy Board records.
"""

import json
from pathlib import Path

from src.config.paths import DATA_DIR
from src.ingestion.taxonomy_loader import load_taxonomy


DATA_FOLDER = DATA_DIR
SOURCE_FOLDER_NAME = "source"

IGNORE_FOLDERS = {
    "archive", "generated", "staging", "reports",
    "output", "__pycache__",
}

LEGACY_BOARD_ROOT = "Board"


def _is_operational_path(parts):
    return any(part.lower() in IGNORE_FOLDERS for part in parts)


def _normalise(value):
    return value.lower()


def _validate_source_folder(source_folder, data_root, taxonomy):
    relative_parts = source_folder.relative_to(data_root).parts

    if not relative_parts or relative_parts[-1].lower() != SOURCE_FOLDER_NAME:
        return None

    if _is_operational_path(relative_parts):
        return None

    if len(relative_parts) < 5:
        return None

    category = relative_parts[-2].lower()

    if category not in taxonomy["source_categories"]:
        return None

    # Legacy Board hierarchy:
    # Board/<board>/<class>/<subject>/<category>/source
    if relative_parts[0] == LEGACY_BOARD_ROOT:
        if len(relative_parts) != 6:
            return None

        _, board, grade, subject, _, _ = relative_parts
        board = _normalise(board)
        grade = _normalise(grade)
        subject = _normalise(subject)

        board_config = taxonomy["boards"].get(board)
        if not board_config:
            return None

        if grade not in board_config["classes"]:
            return None

        if subject not in board_config["subjects"]:
            return None

        return {
            "board": board.upper(),
            "grade": grade[5:] if grade.startswith("class") else grade,
            "subject": subject.title(),
            "source_type": category,
            "education_type": "school",
            "authority": board,
            "academic_details": {
                "class": grade,
                "subject": subject,
            },
        }

    # Configurable hierarchy:
    # <education_type>/<authority>/<academic dimensions>/<category>/source
    education_type = _normalise(relative_parts[0])
    education = taxonomy["education_types"].get(education_type)

    if education is None:
        return None

    authority = _normalise(relative_parts[1])
    authority_config = education["authorities"].get(authority)

    if authority_config is None:
        return None

    hierarchy = education["hierarchy"]

    if len(relative_parts) != len(hierarchy) + 4:
        return None

    selected_values = relative_parts[2:-2]

    academic_details = {}

    field_map = {
        "class": "classes",
        "subject": "subjects",
    }

    for dimension, value in zip(hierarchy, selected_values):
        value = _normalise(value)
        config_field = field_map.get(dimension, dimension)

        if value not in authority_config[config_field]:
            return None

        academic_details[dimension] = value

    result = {
        "education_type": education_type,
        "authority": authority,
        "academic_details": academic_details,
        "source_type": category,
    }

    # Preserve legacy-compatible fields for School records.
    if education_type == "school":
        result["board"] = authority.upper()

        for dimension, value in academic_details.items():
            if dimension == "class":
                result["grade"] = (
                    value[5:] if value.startswith("class") else value
                )
            elif dimension == "subject":
                result["subject"] = value.title()

    return result


def _discover_pdfs(source_folder):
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


def scan_documents(data_folder=DATA_FOLDER, source_folder=None):
    data_root = Path(data_folder).resolve()
    registry_file = data_root / "document_registry.json"

    taxonomy = load_taxonomy()

    if registry_file.exists():
        registry = json.loads(registry_file.read_text(encoding="utf-8"))
    else:
        registry = []

    registry_by_path = {}
    highest_id = 0

    for record in registry:
        registry_by_path[record["path"]] = record

        try:
            number = int(record["document_id"].replace("DOC", ""))
            highest_id = max(highest_id, number)
        except (ValueError, TypeError, AttributeError):
            continue

    next_id = highest_id + 1

    if source_folder is None:
        source_folders = sorted(
            path for path in data_root.rglob(SOURCE_FOLDER_NAME)
            if path.is_dir()
        )
    else:
        target = Path(source_folder).resolve()

        if not target.is_relative_to(data_root):
            raise ValueError(f"Target folder is outside data root: {target}")

        if not target.is_dir():
            raise ValueError(f"Target source folder does not exist: {target}")

        if _validate_source_folder(target, data_root, taxonomy) is None:
            raise ValueError(f"Invalid academic source folder: {target}")

        source_folders = [target]

    registered_new = 0
    skipped_existing = 0

    for folder in source_folders:
        metadata = _validate_source_folder(folder, data_root, taxonomy)

        if metadata is None:
            continue

        folder_metadata = []

        for pdf_file in _discover_pdfs(folder):
            relative_path = str(
                pdf_file.relative_to(data_root)
            ).replace("\\", "/")

            if relative_path in registry_by_path:
                record = registry_by_path[relative_path]
                skipped_existing += 1
            else:
                record = {
                    "document_id": f"DOC{next_id:06d}",
                    "file": pdf_file.name,
                    "path": relative_path,
                    **metadata,
                    "status": "RAW",
                }

                registry.append(record)
                registry_by_path[relative_path] = record
                next_id += 1
                registered_new += 1

            folder_metadata.append(record)

        (folder / "metadata.json").write_text(
            json.dumps(folder_metadata, indent=4),
            encoding="utf-8",
        )

    registry.sort(key=lambda item: item["document_id"])

    registry_file.write_text(
        json.dumps(registry, indent=4),
        encoding="utf-8",
    )

    print(f"[SCANNER] Existing records encountered: {skipped_existing}")
    print(f"[SCANNER] New documents registered: {registered_new}")

    return registry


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
