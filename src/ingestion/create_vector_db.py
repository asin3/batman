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

from src.config.paths import VECTOR_DB_DIR
from src.ingestion.artifact_paths import (
    get_document_staging_root,
    get_chunks_path,
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]
REGISTRY_FILE = PROJECT_ROOT / "data" / "document_registry.json"

VECTOR_DB = Path(
    os.getenv("BATMAN_VECTOR_DB_DIR", str(VECTOR_DB_DIR))
)

COLLECTION_NAME = os.getenv(
    "BATMAN_VECTOR_COLLECTION", "icse_class10"
)

EMBEDDING_MODEL_NAME = os.getenv(
    "BATMAN_EMBEDDING_MODEL", "all-MiniLM-L6-v2"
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
    source_pdf = PROJECT_ROOT / "data" / document["path"]

    processing = document.get("processing") or {}
    engine = processing.get("engine")

    if not engine:
        raise ValueError(
            f"{document['document_id']}: extraction engine is not registered"
        )

    engine = engine.lower().strip()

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

    # Verify all expected IDs and their stored content.
    result = collection.get(
        ids=ids,
        include=["documents", "metadatas"],
    )

    stored_ids = result.get("ids") or []
    stored_documents = result.get("documents") or []

    if set(stored_ids) != set(ids):
        raise RuntimeError(
            f"{document_id}: indexed ID verification failed"
        )

    if len(stored_documents) != len(chunks):
        raise RuntimeError(
            f"{document_id}: indexed document count mismatch"
        )

    stored_by_id = dict(zip(stored_ids, stored_documents))
    expected_by_id = dict(zip(ids, contents))

    if stored_by_id != expected_by_id:
        raise RuntimeError(
            f"{document_id}: indexed content verification failed"
        )

    if progress_callback:
        progress_callback({"stage": "indexing", "status": "completed",
                           "document_id": document_id, "chunks": len(chunks)})

    print(
        f"[VERIFIED] {document_id}: {len(chunks)} chunks"
    )

    return len(chunks)


def _index_selected_documents(registry, eligible_documents, progress_callback=None):
    """Index the supplied registry documents and return an execution summary."""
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
    model = SentenceTransformer(EMBEDDING_MODEL_NAME)

    client = chromadb.PersistentClient(path=str(VECTOR_DB))
    collection = client.get_or_create_collection(name=COLLECTION_NAME)

    for document in eligible_documents:
        document_id = document["document_id"]
        print(f"\n[PROCESSING] {document_id}")

        try:
            indexed_chunks = index_document(document, collection, model, progress_callback)

            if not indexed_chunks:
                summary["skipped"].append(document_id)
                continue

            # Update lifecycle only after successful ChromaDB verification.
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
            continue

    print("\n" + "=" * 55)
    print("INDEXING SUMMARY")
    print("=" * 55)
    print(f"Documents indexed : {summary['documents_indexed']}")
    print(f"Chunks indexed    : {summary['chunks_indexed']}")
    print(f"Failed documents  : {len(summary['failed'])}")
    print(f"Skipped documents : {len(summary['skipped'])}")
    print(f"Collection        : {COLLECTION_NAME}")
    print(f"Vector DB         : {VECTOR_DB}")
    print("=" * 55)

    return summary


def index_documents(document_ids, progress_callback=None):
    """
    Index only the supplied document IDs whose current lifecycle status is
    EXTRACTED. The registry is reloaded so the runner cannot pass stale status.
    """
    if isinstance(document_ids, (str, bytes)):
        raise TypeError("document_ids must be an iterable of document ID strings")

    requested_ids = list(document_ids)

    if any(not isinstance(document_id, str) or not document_id.strip()
           for document_id in requested_ids):
        raise ValueError("Every document ID must be a non-empty string")

    if len(requested_ids) != len(set(requested_ids)):
        raise ValueError("Duplicate document IDs were supplied")

    registry = load_registry()

    if not isinstance(registry, list):
        raise ValueError("Document registry must contain a list")

    registry_matches = {}
    for document in registry:
        document_id = document.get("document_id")
        if document_id in requested_ids:
            registry_matches.setdefault(document_id, []).append(document)

    missing_ids = [
        document_id for document_id in requested_ids
        if document_id not in registry_matches
    ]
    duplicate_registry_ids = [
        document_id for document_id, matches in registry_matches.items()
        if len(matches) != 1
    ]

    if missing_ids:
        raise ValueError(f"Document IDs not found in registry: {missing_ids}")

    if duplicate_registry_ids:
        raise ValueError(
            f"Document IDs are not unique in registry: {duplicate_registry_ids}"
        )

    eligible_documents = []
    skipped = []

    for document_id in requested_ids:
        document = registry_matches[document_id][0]
        if document.get("status") == "EXTRACTED":
            eligible_documents.append(document)
        else:
            skipped.append(document_id)
            if progress_callback:
                progress_callback({
                    "stage": "indexing",
                    "status": "document_skipped",
                    "document_id": document_id,
                    "reason": "Document is not EXTRACTED",
                })

    summary = _index_selected_documents(registry, eligible_documents, progress_callback)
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
