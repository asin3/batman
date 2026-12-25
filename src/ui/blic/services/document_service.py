"""BLIC document service.

Provides targeted document registration and pending-document retrieval.
Delegates registration to the existing document scanner.
Does not execute OCR or downstream ingestion.
"""

import json
from pathlib import Path

from src.config.paths import DATA_DIR
from src.ingestion.document_scanner import scan_documents
from src.ui.blic.services.folder_service import preview_destination


def register_documents(board, grade, subject, category):
    """Register PDFs from one existing taxonomy source folder."""
    preview = preview_destination(board, grade, subject, category)

    if not preview["exists"]:
        raise FileNotFoundError(
            f"Source folder does not exist: {preview['path']}"
        )

    data_root = DATA_DIR.resolve()
    source_path = Path(preview["path"]).resolve()

    try:
        relative_source = source_path.relative_to(data_root)
    except ValueError:
        raise ValueError(
            "Registration source is outside the project data directory."
        )

    if not source_path.is_dir():
        raise NotADirectoryError(source_path)

    registry_file = data_root / "document_registry.json"
    previous_ids = set()

    if registry_file.is_file():
        previous_registry = json.loads(
            registry_file.read_text(encoding="utf-8")
        )
        if not isinstance(previous_registry, list):
            raise ValueError("Document registry must contain a list.")
        previous_ids = {
            record.get("document_id")
            for record in previous_registry
            if isinstance(record, dict)
        }

    registry = scan_documents(
        data_folder=data_root,
        source_folder=source_path,
    )

    source_prefix = relative_source.as_posix() + "/"
    source_documents = [
        record
        for record in registry
        if record.get("path", "").startswith(source_prefix)
    ]

    newly_registered = [
        record
        for record in source_documents
        if record.get("document_id") not in previous_ids
    ]

    return {
        "registered_count": len(newly_registered),
        "documents": source_documents,
    }


def get_pending_documents():
    """Return registry records that are awaiting ingestion (status RAW)."""
    registry_file = DATA_DIR / "document_registry.json"

    if not registry_file.is_file():
        return []

    registry = json.loads(registry_file.read_text(encoding="utf-8"))

    if not isinstance(registry, list):
        raise ValueError("Document registry must contain a list.")

    return [
        record
        for record in registry
        if isinstance(record, dict) and record.get("status") == "RAW"
    ]
