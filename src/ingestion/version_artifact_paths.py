"""Version-isolated artifact paths; preserves legacy V001 layout."""

from pathlib import Path

from src.config.paths import APP_ENV, DATA_DIR
from src.ingestion.artifact_paths import get_document_staging_root


def get_version_staging_root(source_pdf, document_id, version_id):
    if APP_ENV != "DEV":
        raise PermissionError("Version-specific processing is restricted to DEV.")

    if not document_id or not version_id:
        raise ValueError("Document ID and version ID are required.")

    source_pdf = Path(source_pdf).resolve()

    if version_id == "V001":
        return get_document_staging_root(source_pdf, document_id)

    if not version_id.startswith("V") or not version_id[1:].isdigit():
        raise ValueError(f"Invalid version ID: {version_id}")

    data_root = Path(DATA_DIR).resolve()
    source_pdf.relative_to(data_root)

    return (
        data_root / "staging" / document_id / version_id
    )


def get_version_chunks_path(source_pdf, document_id, version_id, engine):
    staging_root = get_version_staging_root(
        source_pdf, document_id, version_id
    )

    if engine == "rapidocr":
        return staging_root / "rapidocr_pilot" / "chunks.json"

    if engine == "docling":
        return staging_root / "chunks.json"

    raise ValueError(f"Unsupported extraction engine: {engine}")
