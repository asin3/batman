"""BLIC document reset service.

Resets incomplete document processing attempts in Dev.
Preserves source PDFs, document identity, and backup artifacts.
"""

import json
import os
import shutil
import tempfile
from pathlib import Path

import chromadb

from src.config.paths import APP_ENV, DATA_DIR, ENV_ROOT, VECTOR_DB_DIR
from src.ingestion.artifact_paths import (
    SUPPORTED_ENGINES,
    get_document_staging_root,
)


COLLECTION_NAME = os.getenv("BATMAN_VECTOR_COLLECTION", "icse_class10")

RESETTABLE_STATUSES = {
    "RAW",
    "EXTRACTED",
    "CHUNKED",
    "EMBEDDED",
    "OCR_DONE",
}


def _atomic_write(path: Path, data):
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            suffix=".tmp",
            delete=False,
        ) as file:
            json.dump(data, file, indent=4, ensure_ascii=False)
            file.flush()
            os.fsync(file.fileno())
            temporary = Path(file.name)

        os.replace(temporary, path)
    finally:
        if temporary and temporary.exists():
            temporary.unlink()


def _resolve_vector_db():
    vector_db = Path(
        os.getenv("BATMAN_VECTOR_DB_DIR", str(VECTOR_DB_DIR))
    ).resolve()

    try:
        vector_db.relative_to(ENV_ROOT.resolve())
    except ValueError:
        raise ValueError(
            "Vector DB path must remain inside the selected environment."
        )

    return vector_db


def _delete_document_vectors(document_id: str):
    """Delete and verify only the selected document's vector records."""
    client = chromadb.PersistentClient(path=str(_resolve_vector_db()))

    collection_names = {
        item.name if hasattr(item, "name") else item
        for item in client.list_collections()
    }

    if COLLECTION_NAME not in collection_names:
        return 0

    collection = client.get_collection(name=COLLECTION_NAME)

    existing = collection.get(
        where={"document_id": document_id},
        include=["metadatas"],
    )
    existing_ids = existing.get("ids") or []

    if existing_ids:
        collection.delete(where={"document_id": document_id})

    remaining = collection.get(
        where={"document_id": document_id},
        include=["metadatas"],
    )

    if remaining.get("ids"):
        raise RuntimeError(
            f"Vector cleanup verification failed for {document_id}."
        )

    return len(existing_ids)


def _remove_known_artifacts(staging_root: Path, document_id: str, engine):
    """Remove known generated artifacts without touching backup directories."""
    removed = []

    def remove_path(path):
        if not path.exists():
            return

        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink()

        removed.append(str(path))

    if engine == "rapidocr":
        remove_path(staging_root / "rapidocr_pilot")
        remove_path(
            staging_root / f".{document_id}_rapidocr_checkpoint"
        )

    elif engine == "docling":
        # Preserve Docling incomplete backups and unknown files.
        for name in (
            "document.json",
            "document.md",
            "chunks.json",
            "figure_manifest.json",
            "pages",
            "figures",
        ):
            remove_path(staging_root / name)

    elif engine is not None:
        raise ValueError(f"Unsupported extraction engine: {engine}")

    return removed


def _persist_reset_state(metadata_file, registry_file, metadata, registry):
    """Persist both state files and restore the first if the second fails."""
    original_metadata = metadata_file.read_bytes()
    original_registry = registry_file.read_bytes()

    try:
        _atomic_write(metadata_file, metadata)
        _atomic_write(registry_file, registry)
    except Exception:
        try:
            metadata_file.write_bytes(original_metadata)
            registry_file.write_bytes(original_registry)
        except Exception as rollback_error:
            raise RuntimeError(
                "Reset state persistence failed and automatic rollback "
                f"also failed: {rollback_error}"
            )
        raise


def reset_document(document_id: str):
    """Reset one incomplete Dev document to RAW."""
    if APP_ENV != "DEV":
        raise PermissionError(
            "Document Reset is restricted to the Dev environment."
        )

    if not isinstance(document_id, str) or not document_id.strip():
        raise ValueError("A valid document ID is required.")

    document_id = document_id.strip()
    data_root = DATA_DIR.resolve()
    registry_file = data_root / "document_registry.json"

    if not registry_file.is_file():
        raise FileNotFoundError("Dev document registry was not found.")

    registry = json.loads(registry_file.read_text(encoding="utf-8"))
    if not isinstance(registry, list):
        raise ValueError("Document registry must contain a list.")

    matches = [
        item for item in registry
        if isinstance(item, dict)
        and item.get("document_id") == document_id
    ]

    if len(matches) != 1:
        raise ValueError(
            f"Expected exactly one registry record for {document_id}; "
            f"found {len(matches)}."
        )

    record = matches[0]
    current_status = record.get("status")

    if current_status not in RESETTABLE_STATUSES:
        raise ValueError(
            f"{document_id} has status {current_status!r}. "
            "Only incomplete documents can be reset; INDEXED documents "
            "are not eligible."
        )

    relative_source = Path(record["path"])
    source_pdf = (data_root / relative_source).resolve()

    try:
        source_pdf.relative_to(data_root)
    except ValueError:
        raise ValueError("Source PDF is outside the Dev data directory.")

    if not source_pdf.is_file():
        raise FileNotFoundError("Original source PDF was not found.")

    metadata_file = source_pdf.parent / "metadata.json"
    if not metadata_file.is_file():
        raise FileNotFoundError("Document metadata file was not found.")

    metadata = json.loads(metadata_file.read_text(encoding="utf-8"))
    if not isinstance(metadata, list):
        raise ValueError("Document metadata must contain a list.")

    metadata_matches = [
        item for item in metadata
        if isinstance(item, dict)
        and item.get("document_id") == document_id
    ]

    if len(metadata_matches) != 1:
        raise ValueError(
            f"Expected exactly one metadata record for {document_id}; "
            f"found {len(metadata_matches)}."
        )

    processing = record.get("processing") or {}
    engine = processing.get("engine")

    if engine:
        engine = engine.lower().strip()
        if engine not in SUPPORTED_ENGINES:
            raise ValueError(f"Unsupported extraction engine: {engine}")

    staging_root = get_document_staging_root(source_pdf, document_id)

    # Cleanup is targeted. If an operation fails, lifecycle is not reset.
    removed_artifacts = _remove_known_artifacts(
        staging_root, document_id, engine
    )

    deleted_vectors = _delete_document_vectors(document_id)

    # Preserve academic identity and all other registry fields.
    for item in (record, metadata_matches[0]):
        item["status"] = "RAW"
        item.pop("processing", None)

    _persist_reset_state(
        metadata_file,
        registry_file,
        metadata,
        registry,
    )

    return {
        "document_id": document_id,
        "previous_status": current_status,
        "status": "RAW",
        "deleted_vector_records": deleted_vectors,
        "removed_artifacts": removed_artifacts,
        "source_preserved": source_pdf.is_file(),
        "engine": engine,
    }
