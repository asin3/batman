"""
Ram Baan — Batman Student unified ingestion command.

Run from the Batman repository root:
    .venv312/bin/python -m src.ingestion.ram_baan
    .venv312/bin/python -m src.ingestion.ram_baan --run
    .venv312/bin/python -m src.ingestion.ram_baan --run --document-id DOC000098

Safety:
- RapidOCR is hard-wired. This command cannot invoke Docling.
- Without --run, this is a read-only preview of the current registry.
- Reports are written under the repository's tmp/ directory.
- Existing components remain responsible for scanning, extraction, chunking,
  and vector indexing.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.config.paths import DATA_DIR


PROJECT_ROOT = Path(__file__).resolve().parents[2]
REGISTRY_FILE = DATA_DIR / "document_registry.json"
REPORT_DIR = PROJECT_ROOT / "tmp"

TERMINAL_STATUSES = {"ARCHIVED"}
VERIFIABLE_INDEX_STATUSES = {"INDEXED", "ACTIVE"}
PENDING_STATUSES = {
    "RAW",
    "REGISTERED",
    "PARSED",
    "METADATA_ENRICHED",
    "CHUNKED",
    "EMBEDDED",
    "EXTRACTED",  # legacy implementation status; handled only as processing evidence
    "OCR_DONE",   # legacy status; never treated as an ADR-007 lifecycle state
}


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _load_registry() -> list[dict[str, Any]]:
    if not REGISTRY_FILE.is_file():
        raise FileNotFoundError(f"Document registry not found: {REGISTRY_FILE}")
    data = json.loads(REGISTRY_FILE.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("document_registry.json must contain a JSON list")
    return data


def _write_report(report: dict[str, Any]) -> Path:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    destination = REPORT_DIR / f"ram_baan_{stamp}.json"
    temporary = destination.with_suffix(".json.tmp")
    temporary.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    temporary.replace(destination)
    return destination


def _chunks_and_vector_verification(document: dict[str, Any]) -> tuple[bool, str, int]:
    """Verify chunk artifact and Chroma records before skipping INDEXED/ACTIVE."""
    from src.ingestion.artifact_paths import (
        get_document_staging_root,
        get_chunks_path,
    )
    from src.ingestion.create_vector_db import (
        COLLECTION_NAME,
        VECTOR_DB,
    )
    import chromadb

    document_id = document["document_id"]
    source_pdf = DATA_DIR / document["path"]
    engine = (document.get("processing") or {}).get("engine", "rapidocr")
    engine = str(engine).lower().strip()

    chunks_file = get_chunks_path(
        get_document_staging_root(
            source_pdf,
            document_id,
            document.get("version_id"),
        ),
        engine,
    )
    if not chunks_file.is_file():
        return False, f"chunks.json missing: {chunks_file}", 0

    chunks = json.loads(chunks_file.read_text(encoding="utf-8"))
    if not isinstance(chunks, list) or not chunks:
        return False, "chunks.json is empty or not a list", 0

    expected_ids: list[str] = []
    expected_content: list[str] = []
    version_id = document.get("version_id")
    for index, chunk in enumerate(chunks):
        if not isinstance(chunk, dict) or not isinstance(chunk.get("content"), str):
            return False, f"invalid chunk at position {index}", len(chunks)
        content = chunk["content"].strip()
        if not content:
            return False, f"empty chunk at position {index}", len(chunks)
        chunk_id = chunk.get("id") or index
        if version_id and version_id != "V001":
            expected_ids.append(f"{document_id}_{version_id}_{chunk_id}")
        else:
            expected_ids.append(f"{document_id}_{chunk_id}")
        expected_content.append(chunk["content"])

    if len(expected_ids) != len(set(expected_ids)):
        return False, "duplicate chunk IDs", len(chunks)

    client = chromadb.PersistentClient(path=str(VECTOR_DB))
    try:
        collection = client.get_collection(name=COLLECTION_NAME)
    except Exception:
        return False, f"ChromaDB collection not found: {COLLECTION_NAME}", len(chunks)

    result = collection.get(
        ids=expected_ids,
        include=["documents", "metadatas"],
    )
    if set(result.get("ids") or []) != set(expected_ids):
        return False, "ChromaDB IDs do not match expected chunk IDs", len(chunks)

    stored_content = result.get("documents") or []
    stored_metadata = result.get("metadatas") or []
    if len(stored_content) != len(expected_ids) or len(stored_metadata) != len(expected_ids):
        return False, "ChromaDB content/metadata count mismatch", len(chunks)

    stored_by_id = {
        item_id: (content, metadata or {})
        for item_id, content, metadata
        in zip(result.get("ids") or [], stored_content, stored_metadata)
    }
    for item_id, content in zip(expected_ids, expected_content):
        stored = stored_by_id.get(item_id)
        if stored is None or stored[0] != content:
            return False, f"ChromaDB content mismatch: {item_id}", len(chunks)
        metadata = stored[1]
        if metadata.get("document_id") != document_id:
            return False, f"ChromaDB document_id mismatch: {item_id}", len(chunks)
        expected_version = version_id if version_id and version_id != "V001" else None
        if metadata.get("version_id") != expected_version:
            return False, f"ChromaDB version_id mismatch: {item_id}", len(chunks)

    return True, "version-specific chunks and ChromaDB records verified", len(chunks)


def _select_documents(
    registry: list[dict[str, Any]],
    requested_id: str | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    selected: list[dict[str, Any]] = []
    skipped: list[dict[str, str]] = []

    for document in registry:
        document_id = document.get("document_id")
        if requested_id and document_id != requested_id:
            continue

        status = str(document.get("status") or "RAW").upper()
        if status in TERMINAL_STATUSES:
            skipped.append({"document_id": document_id, "reason": "ARCHIVED"})
        elif status in VERIFIABLE_INDEX_STATUSES:
            valid, reason, count = _chunks_and_vector_verification(document)
            if valid:
                skipped.append({
                    "document_id": document_id,
                    "reason": f"{status}: {reason} ({count} chunks)",
                })
            else:
                selected.append(document)
        elif status in PENDING_STATUSES:
            selected.append(document)
        else:
            # Unknown states are not silently processed.
            skipped.append({
                "document_id": document_id,
                "reason": f"unrecognized lifecycle status: {status}",
            })

    if requested_id and not any(
        item.get("document_id") == requested_id for item in registry
    ):
        raise ValueError(f"Document ID not found: {requested_id}")

    return selected, skipped


def _run_one(
    document_id: str,
    version_id: str | None = None,
    retry_page: int | None = None,
) -> dict[str, Any]:
    """Run one registered document or one isolated replacement version."""
    from src.ingestion.pipeline_runner import run_pipeline

    if version_id:
        from src.ui.blic.services.version_service import (
            get_processing_document,
            update_version_processing_state,
        )

        candidate = get_processing_document(document_id, version_id)
        result = run_pipeline(
            pilot_mode=True,
            pilot_documents=[document_id],
            project_root=PROJECT_ROOT,
            extraction_engine="rapidocr",
            document_overrides=[candidate],
        )
        indexing = result.get("indexing")
        if indexing is None:
            raise RuntimeError(
                f"{document_id}/{version_id}: pipeline did not return indexing results"
            )

        if indexing.get("failed") or indexing.get("documents_indexed") != 1:
            raise RuntimeError(
                f"{document_id}/{version_id}: indexing did not complete successfully"
            )

        update_version_processing_state(
            document_id, version_id, status="INDEXED", engine="rapidocr"
        )
        return {
            "pipeline": result,
            "indexing": indexing,
            "final_status": "INDEXED",
            "version_id": version_id,
        }

    pipeline_options = {}
    if retry_page is not None:
        pipeline_options["retry_pages_by_document"] = {
            document_id: [retry_page]
        }

    result = run_pipeline(
        pilot_mode=True,
        pilot_documents=[document_id],
        project_root=PROJECT_ROOT,
        extraction_engine="rapidocr",
        **pipeline_options,
    )

    indexing = result.get("indexing")
    current = next(
        (item for item in _load_registry()
         if item.get("document_id") == document_id),
        None,
    )
    if current is None:
        raise RuntimeError(f"{document_id}: disappeared from registry after pipeline")

    if indexing is None and current.get("status") != "INDEXED":
        from src.ingestion.create_vector_db import index_documents
        indexing = index_documents([document_id])

    final_record = next(
        (item for item in _load_registry()
         if item.get("document_id") == document_id),
        None,
    )
    return {
        "pipeline": result,
        "indexing": indexing,
        "final_status": (final_record or {}).get("status"),
    }


def run(
    *,
    execute: bool,
    document_id: str | None = None,
    version_id: str | None = None,
    retry_page: int | None = None,
) -> dict[str, Any]:
    if retry_page is not None:
        if isinstance(retry_page, bool) or not isinstance(retry_page, int) or retry_page < 1:
            raise ValueError("retry_page must be a positive 1-based page number")
        if not execute or not document_id or version_id:
            raise ValueError("Page retry requires execution of one registered document")

    started_at = _utc_now()
    report: dict[str, Any] = {
        "command": "Ram Baan",
        "version": "0.1.0",
        "started_at": started_at,
        "finished_at": None,
        "mode": "execute" if execute else "preview",
        "extraction_engine": "rapidocr",
        "docling_enabled": False,
        "registered_total": None,
        "selected_total": 0,
        "skipped": [],
        "documents": [],
        "overall_status": "PREVIEW" if not execute else "COMPLETED",
        "limitations": [
            "The existing pipeline currently writes EXTRACTED between extraction and indexing; "
            "this is an implementation compatibility state, not an ADR-007 lifecycle state.",
            "The existing Chunk Builder does not yet populate every ADR-007 metadata field "
            "(including Chapter and Topic). This command does not invent missing values.",
            "The existing pipeline's extraction/chunk validation is reused; this command does "
            "not claim semantic OCR accuracy or structured diagram/table understanding.",
        ],
    }

    # A real execution scans first, as required by the CPS. Preview is read-only.
    if execute and not version_id:
        from src.ingestion.document_scanner import scan_documents
        scan_documents(DATA_DIR)

    registry = _load_registry()
    report["registered_total"] = len(registry)

    if version_id:
        if not document_id:
            raise ValueError("document_id is required when version_id is supplied")
        from src.ui.blic.services.version_service import get_processing_document
        candidate = get_processing_document(document_id, version_id)
        selected, skipped = [candidate], []
    else:
        selected, skipped = _select_documents(registry, document_id)

    report["selected_total"] = len(selected)
    report["skipped"] = skipped

    if not execute:
        report["documents"] = [
            {
                "document_id": item.get("document_id"),
                "status": item.get("version_status", item.get("status", "RAW")),
                "action": "would process using RapidOCR",
            }
            for item in selected
        ]
    else:
        for document in selected:
            current_id = document["document_id"]
            item_result: dict[str, Any] = {
                "document_id": current_id,
                "initial_status": document.get("status", "RAW"),
                "started_at": _utc_now(),
            }
            try:
                outcome = _run_one(
                    current_id,
                    version_id=version_id,
                    retry_page=retry_page,
                )
                item_result.update(outcome)
                indexing = outcome.get("indexing") or {}
                if indexing.get("failed") or indexing.get("error"):
                    item_result["outcome"] = "FAILED"
                    item_result["error"] = indexing.get("error") or indexing.get("failed")
                elif outcome.get("final_status") == "INDEXED":
                    item_result["outcome"] = "INDEXED"
                else:
                    item_result["outcome"] = "INCOMPLETE"
                    item_result["error"] = (
                        "Pipeline returned without verified INDEXED status."
                    )
            except Exception as error:
                item_result["outcome"] = "FAILED"
                item_result["error"] = f"{type(error).__name__}: {error}"
                item_result["traceback"] = traceback.format_exc(limit=8)
            item_result["finished_at"] = _utc_now()
            report["documents"].append(item_result)

        outcomes = [item.get("outcome") for item in report["documents"]]
        if any(value == "FAILED" for value in outcomes):
            report["overall_status"] = "COMPLETED_WITH_ERRORS"
        elif any(value == "INCOMPLETE" for value in outcomes):
            report["overall_status"] = "COMPLETED_WITH_INCOMPLETE_DOCUMENTS"
        else:
            report["overall_status"] = "COMPLETED"

    report["finished_at"] = _utc_now()
    report["indexed_count"] = sum(
        1 for item in report["documents"] if item.get("outcome") == "INDEXED"
    )
    report["failed_count"] = sum(
        1 for item in report["documents"] if item.get("outcome") == "FAILED"
    )
    return report


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Batman Student unified ingestion command (RapidOCR only)."
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--run",
        action="store_true",
        help="Execute Ram Baan. Without this flag, only preview the registry.",
    )
    parser.add_argument(
        "--document-id",
        help="Limit preview or execution to one document ID.",
    )
    args = parser.parse_args()

    try:
        report = run(execute=args.run, document_id=args.document_id)
        report_path = _write_report(report)
        print(json.dumps(report, indent=2, ensure_ascii=False))
        print(f"\n[RAM BAAN] Report: {report_path.relative_to(PROJECT_ROOT)}")
        return 1 if report["overall_status"] in {
            "COMPLETED_WITH_ERRORS",
            "COMPLETED_WITH_INCOMPLETE_DOCUMENTS",
        } else 0
    except Exception as error:
        print(f"[RAM BAAN FATAL] {type(error).__name__}: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
