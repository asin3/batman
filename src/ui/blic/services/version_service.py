"""BLIC document version management — Dev-only foundation."""

import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from src.config.paths import APP_ENV, DATA_DIR


VERSION_REGISTRY = DATA_DIR / "document_versions.json"
SCHEMA_VERSION = 1


def _now():
    return datetime.now(timezone.utc).isoformat()


def _require_dev():
    if APP_ENV != "DEV":
        raise PermissionError("Document version writes are restricted to DEV.")


def _read_json(path, default):
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except Exception:
        Path(temporary).unlink(missing_ok=True)
        raise


def _fingerprint(source):
    digest = hashlib.sha256()
    with source.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _load_registry():
    data = _read_json(VERSION_REGISTRY, {
        "schema_version": SCHEMA_VERSION,
        "documents": {},
    })
    if data.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("Unsupported document version registry schema.")
    if not isinstance(data.get("documents"), dict):
        raise ValueError("Invalid document version registry.")
    return data


def initialize_document_version(document):
    """Register an existing source as V001 without moving or changing it."""
    _require_dev()

    document_id = document.get("document_id")
    relative_path = document.get("path")

    if not document_id or not relative_path:
        raise ValueError("Document ID and source path are required.")

    data_root = Path(DATA_DIR).resolve()
    source = (data_root / relative_path).resolve()
    source.relative_to(data_root)

    if not source.is_file():
        raise FileNotFoundError(source)

    registry = _load_registry()
    documents = registry["documents"]

    if document_id in documents:
        return documents[document_id]

    version = {
        "version_id": "V001",
        "source_file": source.name,
        "source_path": str(relative_path).replace("\\", "/"),
        "sha256": _fingerprint(source),
        "size_bytes": source.stat().st_size,
        "engine": (document.get("processing") or {}).get("engine"),
        "status": document.get("status", "RAW"),
        "created_at": _now(),
        "activated_at": _now(),
    }

    entry = {
        "document_id": document_id,
        "active_version_id": "V001",
        "versions": [version],
    }

    documents[document_id] = entry
    _atomic_write(VERSION_REGISTRY, registry)
    return entry


def get_document_versions(document_id):
    """Return version history; initialize legacy documents on first access."""
    source_registry = _read_json(
        Path(DATA_DIR) / "document_registry.json", []
    )
    matches = [
        item for item in source_registry
        if item.get("document_id") == document_id
    ]
    if len(matches) != 1:
        raise ValueError(
            f"Expected one registered document for {document_id}; "
            f"found {len(matches)}."
        )
    return initialize_document_version(matches[0])


def list_document_versions():
    """Return version records already present; does not modify the registry."""
    return _load_registry()["documents"]


def get_processing_document(document_id, version_id):
    """Build an isolated processing record for a selected document version."""
    _require_dev()

    entry = get_document_versions(document_id)
    matches = [
        version for version in entry["versions"]
        if version.get("version_id") == version_id
    ]
    if len(matches) != 1:
        raise ValueError(
            f"Expected one {version_id} record for {document_id}; "
            f"found {len(matches)}."
        )

    source = (Path(DATA_DIR) / matches[0]["source_path"]).resolve()
    source.relative_to(Path(DATA_DIR).resolve())

    if not source.is_file():
        raise FileNotFoundError(source)

    registry_path = Path(DATA_DIR) / "document_registry.json"
    records = _read_json(registry_path, [])
    documents = [
        item for item in records
        if item.get("document_id") == document_id
    ]
    if len(documents) != 1:
        raise ValueError(f"Invalid registry entry for {document_id}.")

    processing_document = dict(documents[0])
    processing_document["path"] = matches[0]["source_path"]
    processing_document["version_id"] = version_id
    processing_document["version_status"] = matches[0]["status"]
    return processing_document


def update_version_processing_state(
    document_id: str,
    version_id: str,
    *,
    status: str,
    engine: str | None = None,
    error: str | None = None,
) -> dict:
    """Update one version record without changing the logical document registry."""
    _require_dev()

    allowed = {"RAW", "PROCESSING", "EXTRACTED", "INDEXED", "FAILED"}
    if status not in allowed:
        raise ValueError(f"Unsupported version status: {status}")

    registry = _load_registry()
    document_versions = registry["documents"].get(document_id)

    if not isinstance(document_versions, dict):
        raise ValueError(f"Version history not found: {document_id}")

    matches = [
        item for item in document_versions.get("versions", [])
        if item.get("version_id") == version_id
    ]
    if len(matches) != 1:
        raise ValueError(
            f"Expected one version record for {document_id}/{version_id}; "
            f"found {len(matches)}."
        )

    version = matches[0]
    version["status"] = status
    version["updated_at"] = _now()

    if engine:
        version["engine"] = engine

    if error:
        version["error"] = error
    else:
        version.pop("error", None)

    _atomic_write(VERSION_REGISTRY, registry)
    return dict(version)

def _set_active_version(document_id: str, version_id: str, action: str) -> dict:
    """Activate a validated version without deleting or modifying its files."""
    _require_dev()

    registry = _load_registry()
    entry = registry["documents"].get(document_id)
    if not isinstance(entry, dict):
        raise ValueError(f"Version history not found: {document_id}")

    versions = entry.get("versions", [])
    matches = [
        version for version in versions
        if version.get("version_id") == version_id
    ]
    if len(matches) != 1:
        raise ValueError(f"Version not found: {document_id}/{version_id}")

    target = matches[0]
    if target.get("status") != "INDEXED":
        raise ValueError("Only successfully INDEXED versions can be activated.")

    previous_id = entry.get("active_version_id")
    if previous_id == version_id:
        raise ValueError(f"{version_id} is already the active version.")

    now = _now()
    previous = next(
        (v for v in versions if v.get("version_id") == previous_id), None
    )
    if previous is None:
        raise ValueError("Current active version record is missing.")
    if previous.get("status") != "INDEXED":
        raise ValueError("Current active version is not validated as INDEXED.")

    previous["deactivated_at"] = now
    target["activated_at"] = now
    target.pop("deactivated_at", None)

    entry["active_version_id"] = version_id
    entry.setdefault("activation_history", []).append({
        "action": action,
        "from_version_id": previous_id,
        "to_version_id": version_id,
        "timestamp": now,
    })

    _atomic_write(VERSION_REGISTRY, registry)
    return {
        "document_id": document_id,
        "active_version_id": version_id,
        "previous_version_id": previous_id,
        "action": action,
    }


def activate_document_version(document_id: str, version_id: str) -> dict:
    """Activate a successfully indexed candidate version."""
    return _set_active_version(document_id, version_id, "ACTIVATE")


def rollback_document_version(document_id: str, version_id: str) -> dict:
    """Reactivate a previously indexed version."""
    return _set_active_version(document_id, version_id, "ROLLBACK")
