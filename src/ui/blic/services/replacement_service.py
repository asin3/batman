"""Safe, versioned replacement uploads for BLIC. DEV only."""

import re
from pathlib import Path

from src.config.paths import APP_ENV, DATA_DIR
from src.ui.blic.services.version_service import (
    _atomic_write,
    _fingerprint,
    _load_registry,
    _now,
    get_document_versions,
)

MAX_PDF_BYTES = 100 * 1024 * 1024


def upload_replacement(document_id, uploaded_file):
    if APP_ENV != "DEV":
        raise PermissionError("Replacement uploads are restricted to DEV.")

    if not re.fullmatch(r"DOC\d{6}", str(document_id)):
        raise ValueError("Invalid Document ID.")

    filename = Path(uploaded_file.filename or "").name
    if not filename.lower().endswith(".pdf"):
        raise ValueError("Only PDF files are accepted.")

    content = uploaded_file.file.read(MAX_PDF_BYTES + 1)
    if not content.startswith(b"%PDF-"):
        raise ValueError("The uploaded file is not a valid PDF.")
    if len(content) > MAX_PDF_BYTES:
        raise ValueError("PDF exceeds the 100 MB upload limit.")

    entry = get_document_versions(document_id)
    registry = _load_registry()
    entry = registry["documents"][document_id]

    existing_numbers = [
        int(item["version_id"][1:])
        for item in entry["versions"]
        if re.fullmatch(r"V\d{3,}", item.get("version_id", ""))
    ]
    next_number = max(existing_numbers, default=0) + 1
    version_id = f"V{next_number:03d}"

    version_dir = (
        Path(DATA_DIR) / "document_versions" / document_id
        / version_id / "source"
    )
    version_dir.mkdir(parents=True, exist_ok=False)
    destination = version_dir / filename

    try:
        with destination.open("xb") as handle:
            handle.write(content)

        relative_path = destination.relative_to(Path(DATA_DIR)).as_posix()
        version = {
            "version_id": version_id,
            "source_file": filename,
            "source_path": relative_path,
            "sha256": _fingerprint(destination),
            "size_bytes": len(content),
            "engine": None,
            "status": "RAW",
            "created_at": _now(),
            "activated_at": None,
            "is_candidate": True,
        }

        entry["versions"].append(version)
        _atomic_write(Path(DATA_DIR) / "document_versions.json", registry)
        return version

    except Exception:
        if destination.exists():
            destination.unlink()
        try:
            version_dir.rmdir()
            version_dir.parent.rmdir()
        except OSError:
            pass
        raise
