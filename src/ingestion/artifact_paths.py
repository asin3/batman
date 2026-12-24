"""
Batman Student — Knowledge Artifact Path Resolver

Centralizes document staging and extraction artifact paths.
This module resolves existing paths; it does not move or create artifacts.
"""

from pathlib import Path


SUPPORTED_ENGINES = {"rapidocr", "docling"}


def get_document_staging_root(source_pdf: Path, document_id: str) -> Path:
    """Return the document-level staging directory."""
    source_pdf = Path(source_pdf).resolve()

    return source_pdf.parent.parent / "staging" / document_id


def get_extraction_artifact_dir(
    staging_root: Path,
    engine: str,
) -> Path:
    """Resolve the existing output directory for an extraction engine."""
    engine = engine.lower().strip()

    if engine not in SUPPORTED_ENGINES:
        raise ValueError(f"Unsupported extraction engine: {engine}")

    staging_root = Path(staging_root)

    if engine == "rapidocr":
        return staging_root / "rapidocr_pilot"

    # Preserve the existing Docling document-level location.
    return staging_root


def get_chunks_path(staging_root: Path, engine: str) -> Path:
    """Return chunks.json from the selected engine's artifact directory."""
    return get_extraction_artifact_dir(staging_root, engine) / "chunks.json"
