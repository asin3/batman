"""Document Library read service for BLIC."""

from pathlib import Path

from src.config.paths import APP_ENV, DATA_DIR
from src.ui.blic.services.version_service import get_document_versions


def get_document_library():
    registry_path = Path(DATA_DIR) / "document_registry.json"

    if not registry_path.is_file():
        return []

    import json
    with registry_path.open("r", encoding="utf-8") as handle:
        records = json.load(handle)

    if not isinstance(records, list):
        raise ValueError("Document registry must contain a list.")

    result = []
    for document in records:
        document_id = document.get("document_id")
        if not document_id:
            continue

        item = dict(document)
        item["versions"] = []
        item["active_version_id"] = None

        if APP_ENV == "DEV":
            version_entry = get_document_versions(document_id)
            item["versions"] = version_entry["versions"]
            item["active_version_id"] = version_entry["active_version_id"]

        result.append(item)

    return result
