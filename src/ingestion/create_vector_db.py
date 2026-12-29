"""
Batman Student — Central Knowledge Indexer

Responsibilities:
- Resolve document chunks using the registered extraction engine.
- Generate embeddings.
- Upsert chunks into the central ChromaDB collection.
- Verify indexing before updating document lifecycle status.

No indexing occurs when this module is imported.
"""

import json
import os
import tempfile
from pathlib import Path

import chromadb
from sentence_transformers import SentenceTransformer

from src.config.paths import DATA_DIR, ENV_ROOT, VECTOR_DB_DIR
from src.config.settings import EMBEDDING_MODEL
from src.ingestion.artifact_paths import (
    get_document_staging_root,
    get_chunks_path,
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]
REGISTRY_FILE = DATA_DIR / "document_registry.json"

VECTOR_DB = Path(
    os.getenv("BATMAN_VECTOR_DB_DIR", str(VECTOR_DB_DIR))
).resolve()

try:
    VECTOR_DB.relative_to(ENV_ROOT.resolve())
except ValueError:
    raise ValueError(
        f"BATMAN_VECTOR_DB_DIR must remain inside the selected "
        f"environment root: {ENV_ROOT}"
    )

COLLECTION_NAME = os.getenv(
    "BATMAN_VECTOR_COLLECTION", "icse_class10"
)


INCLUDE_INDEXED = (
    os.getenv("BATMAN_INCLUDE_INDEXED", "false").lower() == "true"
)

TARGET_DOCUMENT_ID = os.getenv("BATMAN_DOCUMENT_ID")


def load_registry():
    with REGISTRY_FILE.open("r", encoding="utf-8") as file:
        return json.load(file)


def save_registry_atomically(registry):
    """Write registry to a temporary file, then replace the original."""
    temp_path = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=REGISTRY_FILE.parent,
            delete=False,
            suffix=".tmp",
        ) as file:
            json.dump(
                registry,
                file,
                indent=4,
                ensure_ascii=False,
            )
            file.flush()
            os.fsync(file.fileno())
            temp_path = Path(file.name)

        os.replace(temp_path, REGISTRY_FILE)

    finally:
        if temp_path and temp_path.exists():
            temp_path.unlink()


def persist_indexed_status(registry, document):
    """Persist INDEXED status, restoring memory if persistence fails."""
    had_status = "status" in document
    previous_status = document.get("status")

    document["status"] = "INDEXED"

    try:
        save_registry_atomically(registry)
    except Exception:
        if had_status:
            document["status"] = previous_status
        else:
            document.pop("status", None)
        raise


def resolve_chunks_file(document):
    """Resolve chunks.json using the document's registered engine."""
    source_pdf = DATA_DIR / document["path"]

    processing = document.get("processing") or {}
    engine = processing.get("engine")

    if not engine:
        raise ValueError(
            f"{document['document_id']}: extraction engine is not registered"
        )

    engine = engine.lower().strip()

    version_id = document.get("version_id")

    if version_id and version_id != "V001":
        from src.ingestion.version_artifact_paths import get_version_chunks_path
        return get_version_chunks_path(
            source_pdf,
            document["document_id"],
            version_id,
            engine,
        )

    staging_root = get_document_staging_root(
        source_pdf,
        document["document_id"],
    )

    return get_chunks_path(staging_root, engine)


def make_chunk_metadata(document, chunk, index):
    """Build Chroma-compatible metadata without discarding source fields."""
    metadata = {
        "document_id": document["document_id"],
        "chunk_id": str(chunk.get("id") or index),
        "chunk_index": index,
    }

    version_id = document.get("version_id")
    if version_id and version_id != "V001":
        metadata["version_id"] = version_id

    fields = (
        "subject",
        "board",
        "grade",
        "source_type",
    )

    for field in fields:
        value = document.get(field)
        if value is not None:
            metadata[field] = str(value)

    chunk_fields = (
        "heading",
        "page",
        "label",
        "parent",
        "children",
        "source_objects",
        "figure_refs",
        "table_refs",
    )

    for field in chunk_fields:
        value = chunk.get(field)

        if value is None:
            continue

        if isinstance(value, (dict, list, tuple)):
            value = json.dumps(value, ensure_ascii=False)

        if isinstance(value, (str, int, float, bool)):
            metadata[field] = value
        else:
            metadata[field] = str(value)

    return metadata


def index_document(document, collection, model, progress_callback=None):
    """Index one document and verify every expected chunk."""
    document_id = document["document_id"]
    chunk_file = resolve_chunks_file(document)

    if not chunk_file.is_file():
        print(f"[MISSING] {document_id}: {chunk_file}")
        if progress_callback:
            progress_callback({
                "stage": "indexing",
                "status": "document_skipped",
                "document_id": document_id,
                "reason": "chunks.json missing",
            })
        return False

    with chunk_file.open("r", encoding="utf-8") as file:
        chunks = json.load(file)

    if not isinstance(chunks, list) or not chunks:
        raise ValueError(
            f"{document_id}: chunks.json is empty or invalid"
        )

    for chunk in chunks:
        if not isinstance(chunk, dict) or not chunk.get("content"):
            raise ValueError(
                f"{document_id}: invalid chunk content"
            )

    # Use stable source chunk IDs where available.
    version_id = document.get("version_id")
    if version_id and version_id != "V001":
        ids = [
            f"{document_id}_{version_id}_{chunk.get('id') or index}"
            for index, chunk in enumerate(chunks)
        ]
    else:
        ids = [
            f"{document_id}_{chunk.get('id') or index}"
            for index, chunk in enumerate(chunks)
        ]

    if len(ids) != len(set(ids)):
        raise ValueError(f"{document_id}: duplicate chunk IDs")

    contents = [chunk["content"] for chunk in chunks]

    if progress_callback:
        progress_callback({"stage": "embedding", "status": "started",
                           "document_id": document_id, "chunks": len(contents)})

    embeddings = model.encode(contents).tolist()

    if progress_callback:
        progress_callback({"stage": "embedding", "status": "completed",
                           "document_id": document_id, "chunks": len(embeddings)})

    if len(embeddings) != len(chunks):
        raise RuntimeError(
            f"{document_id}: embedding count mismatch"
        )

    metadatas = [
        make_chunk_metadata(document, chunk, index)
        for index, chunk in enumerate(chunks)
    ]

    # Upsert makes retries safe. Existing unrelated records are untouched.
    if progress_callback:
        progress_callback({"stage": "indexing", "status": "started",
                           "document_id": document_id, "chunks": len(ids)})

    collection.upsert(
        ids=ids,
        embeddings=embeddings,
        documents=contents,
        metadatas=metadatas,
    )

    # Verify expected IDs, content and version metadata by ID.
    result = collection.get(
        ids=ids,
        include=["documents", "metadatas"],
    )

    stored_ids = result.get("ids") or []
    if set(stored_ids) != set(ids):
        raise RuntimeError(
            f"{document_id}: indexed ID verification failed"
        )

    stored_documents = result.get("documents") or []
    stored_metadatas = result.get("metadatas") or []
    if len(stored_documents) != len(ids) or len(stored_metadatas) != len(ids):
        raise RuntimeError(
            f"{document_id}: indexed document/metadata count mismatch"
        )

    stored_by_id = {
        item_id: (content, metadata or {})
        for item_id, content, metadata
        in zip(stored_ids, stored_documents, stored_metadatas)
    }

    for item_id, expected_content, expected_metadata in zip(ids, contents, metadatas):
        stored = stored_by_id.get(item_id)
        if stored is None or stored[0] != expected_content:
            raise RuntimeError(
                f"{document_id}: indexed content verification failed for {item_id}"
            )
        actual_metadata = stored[1]
        for field in ("document_id", "version_id"):
            expected_value = expected_metadata.get(field)
            actual_value = actual_metadata.get(field)
            if actual_value != expected_value:
                raise RuntimeError(
                    f"{document_id}: {field} metadata mismatch for {item_id}"
                )

    # Remove obsolete chunks for this exact document version only.
    all_document_records = collection.get(
        where={"document_id": document_id},
        include=["metadatas"],
    )
    all_ids = all_document_records.get("ids") or []
    all_metadata = all_document_records.get("metadatas") or []

    version_id = document.get("version_id")
    if version_id and version_id != "V001":
        same_version = [
            item_id
            for item_id, metadata in zip(all_ids, all_metadata)
            if (metadata or {}).get("version_id") == version_id
        ]
    else:
        same_version = [
            item_id
            for item_id, metadata in zip(all_ids, all_metadata)
            if (metadata or {}).get("version_id") in (None, "V001")
        ]

    stale_ids = sorted(set(same_version) - set(ids))
    if stale_ids:
        collection.delete(ids=stale_ids)

    # Confirm the version now contains exactly the expected chunk IDs.
    final_records = collection.get(
        where={"document_id": document_id},
        include=["metadatas"],
    )
    final_ids = final_records.get("ids") or []
    final_metadata = final_records.get("metadatas") or []

    if version_id and version_id != "V001":
        final_version_ids = {
            item_id
            for item_id, metadata in zip(final_ids, final_metadata)
            if (metadata or {}).get("version_id") == version_id
        }
    else:
        final_version_ids = {
            item_id
            for item_id, metadata in zip(final_ids, final_metadata)
            if (metadata or {}).get("version_id") in (None, "V001")
        }

    if final_version_ids != set(ids):
        raise RuntimeError(
            f"{document_id}: stale-version chunk cleanup verification failed"
        )

    if progress_callback:
        progress_callback({"stage": "indexing", "status": "completed",
                           "document_id": document_id, "chunks": len(chunks)})

    print(
        f"[VERIFIED] {document_id}: {len(chunks)} chunks"
    )

    return len(chunks)


def _index_selected_documents(
    registry,
    eligible_documents,
    progress_callback=None,
    persist_lifecycle=True,
):
    """Index documents, optionally without changing registry lifecycle."""
    summary = {
        "documents_indexed": 0,
        "chunks_indexed": 0,
        "failed": [],
        "skipped": [],
    }
    if not eligible_documents:
        print("[INFO] No eligible documents for indexing.")
        return summary

    print("Loading embedding model...")
    model = SentenceTransformer(EMBEDDING_MODEL)
    client = chromadb.PersistentClient(path=str(VECTOR_DB))
    collection = client.get_or_create_collection(name=COLLECTION_NAME)

    for document in eligible_documents:
        document_id = document["document_id"]
        print(f"\\n[PROCESSING] {document_id}")
        try:
            indexed_chunks = index_document(
                document, collection, model, progress_callback
            )
            if not indexed_chunks:
                summary["skipped"].append(document_id)
                continue
            if persist_lifecycle:
                persist_indexed_status(registry, document)
            summary["documents_indexed"] += 1
            summary["chunks_indexed"] += indexed_chunks
            print(f"[INDEXED] {document_id}")
        except Exception as error:
            if progress_callback:
                progress_callback({
                    "stage": "indexing",
                    "status": "document_failed",
                    "document_id": document_id,
                    "error": str(error),
                })
            summary["failed"].append({
                "document_id": document_id,
                "error": str(error),
            })
            print(f"[FAILED] {document_id}: {error}")
            print("Lifecycle status left unchanged.")
    return summary


def index_documents(
    document_ids,
    progress_callback=None,
    document_overrides=None,
):
    """Index registered documents or isolated replacement candidates."""
    if isinstance(document_ids, (str, bytes)):
        raise TypeError("document_ids must be an iterable of document ID strings")

    requested_ids = list(document_ids)
    if any(not isinstance(x, str) or not x.strip() for x in requested_ids):
        raise ValueError("Every document ID must be a non-empty string")
    if len(requested_ids) != len(set(requested_ids)):
        raise ValueError("Duplicate document IDs were supplied")

    registry = load_registry()
    if not isinstance(registry, list):
        raise ValueError("Document registry must contain a list")

    overrides = {}
    for document in document_overrides or []:
        doc_id = document.get("document_id")
        version_id = document.get("version_id")
        if not doc_id or doc_id in overrides:
            raise ValueError("Invalid or duplicate override document ID")
        if not version_id or version_id == "V001":
            raise ValueError("Override must identify a replacement version")
        if doc_id not in requested_ids:
            raise ValueError(f"Override was not requested: {doc_id}")
        if document.get("version_status") != "EXTRACTED":
            raise ValueError(f"{doc_id}/{version_id}: candidate is not EXTRACTED")
        overrides[doc_id] = document

    matches = {}
    for document in registry:
        doc_id = document.get("document_id")
        if doc_id in requested_ids:
            matches.setdefault(doc_id, []).append(document)

    eligible = []
    skipped = []
    for doc_id in requested_ids:
        if doc_id in overrides:
            eligible.append(overrides[doc_id])
            continue
        found = matches.get(doc_id, [])
        if len(found) != 1:
            raise ValueError(
                f"{doc_id}: expected one registry record; found {len(found)}"
            )
        if found[0].get("status") == "EXTRACTED":
            eligible.append(found[0])
        else:
            skipped.append(doc_id)
            if progress_callback:
                progress_callback({
                    "stage": "indexing",
                    "status": "document_skipped",
                    "document_id": doc_id,
                    "reason": "Document is not EXTRACTED",
                })

    normal = [d for d in eligible if not d.get("version_id")]
    candidates = [d for d in eligible if d.get("version_id")]

    summary = _index_selected_documents(registry, normal, progress_callback)
    candidate_summary = _index_selected_documents(
        registry, candidates, progress_callback, persist_lifecycle=False
    )

    for key in ("documents_indexed", "chunks_indexed"):
        summary[key] += candidate_summary[key]
    for key in ("failed", "skipped"):
        summary[key].extend(candidate_summary[key])

    summary["skipped"] = skipped + summary["skipped"]
    return summary


def main():
    """Preserve standalone indexing behaviour and environment filters."""
    registry = load_registry()

    eligible_statuses = {"EXTRACTED"}

    if INCLUDE_INDEXED:
        eligible_statuses.add("INDEXED")

    eligible_documents = [
        document
        for document in registry
        if document.get("status") in eligible_statuses
        and (
            not TARGET_DOCUMENT_ID
            or document.get("document_id") == TARGET_DOCUMENT_ID
        )
    ]

    _index_selected_documents(registry, eligible_documents)


if __name__ == "__main__":
    main()
