
"""
Batman Student — Knowledge Ingestion Pipeline Runner

Orchestrates:
Document Scanner -> Selected Extraction Engine -> Chunk Builder

Supported extraction engines:
- docling (default)
- rapidocr

Governed by ADR-007 and ADR-011.
"""

import argparse
from multiprocessing import get_context
from pathlib import Path
import json
import time


PROJECT_ROOT = Path(__file__).resolve().parents[2]

DOCLING_TIMEOUT_SECONDS = 600
RAPIDOCR_TIMEOUT_SECONDS = 900
WORKER_SHUTDOWN_GRACE_SECONDS = 10
POLL_INTERVAL_SECONDS = 0.2

SUPPORTED_ENGINES = {"docling", "rapidocr"}



def _atomic_write_json(path, data):
    """Atomically persist JSON in the destination directory."""
    import os
    import tempfile

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(data, file, indent=4, ensure_ascii=False)
            file.write("\n")
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, path)
    except Exception:
        try:
            Path(temporary).unlink(missing_ok=True)
        finally:
            raise


def _update_document_processing_state(project_root, document, engine,
                                      attempt_status, lifecycle_status="RAW", error=None):
    """Keep registry and source metadata aligned without inventing ADR lifecycle states."""
    project_root = Path(project_root)
    source_pdf = project_root / "data" / document["path"]
    registry_file = project_root / "data" / "document_registry.json"
    metadata_file = source_pdf.parent / "metadata.json"
    registry = json.loads(registry_file.read_text(encoding="utf-8"))
    metadata = json.loads(metadata_file.read_text(encoding="utf-8"))
    document_id = document["document_id"]
    registry_matches = [x for x in registry if x.get("document_id") == document_id]
    metadata_matches = [x for x in metadata if x.get("document_id") == document_id]
    if len(registry_matches) != 1 or len(metadata_matches) != 1:
        raise ValueError(
            f"Expected exactly one registry and source metadata record for {document_id}; "
            f"found {len(registry_matches)} and {len(metadata_matches)}"
        )
    processing = {
        "engine": engine,
        "status": attempt_status,
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "artifact_folder": f"../staging/{document_id}",
    }
    if attempt_status == "completed":
        processing["processed_at"] = processing["updated_at"]
    if error:
        processing["error"] = error
    for item in (registry_matches[0], metadata_matches[0]):
        if lifecycle_status is not None:
            item["status"] = lifecycle_status
        item["processing"] = dict(processing)
    # Write metadata first; registry second. Both files are backed by atomic replace.
    _atomic_write_json(metadata_file, metadata)
    _atomic_write_json(registry_file, registry)
    return registry


def _docling_worker(connection, registry, pilot_mode, pilot_documents, project_root):
    """Run Docling extraction in an isolated process and report its result."""
    try:
        from src.ingestion.docling_extractor import extract_documents

        extract_documents(
            registry=registry,
            pilot_mode=pilot_mode,
            pilot_documents=pilot_documents,
            project_root=project_root,
        )
        connection.send(("success", None))
    except BaseException as error:
        try:
            connection.send(("error", f"{type(error).__name__}: {error}"))
        except (BrokenPipeError, EOFError, OSError):
            pass
        raise
    finally:
        connection.close()


def _rapidocr_worker(connection, selected_documents, project_root):
    """Run RapidOCR extraction in an isolated process."""
    try:
        from src.ingestion.rapidocr_extractor import extract_pdf

        for document in selected_documents:
            source_pdf = Path(project_root) / "data" / document["path"]
            staging_root = (
                source_pdf.parent.parent
                / "staging"
                / document["document_id"]
            )
            output_folder = staging_root / "rapidocr_pilot"

            # Do not overwrite or mix artifacts from an earlier extraction.
            protected_artifacts = [
                staging_root / "document.json",
                staging_root / "document.md",
                staging_root / "figure_manifest.json",
                staging_root / "pages",
                staging_root / "figures",
                staging_root / "rapidocr_pilot",
                staging_root / "docling_incomplete_backup",
            ]

            existing = [
                str(path)
                for path in protected_artifacts
                if path.is_file()
                or (path.is_dir() and any(path.iterdir()))
            ]
            if existing:
                raise FileExistsError(
                    f"{document['document_id']}: staging already contains "
                    f"artifacts. Refusing to overwrite: {', '.join(existing)}"
                )

            extract_pdf(
                pdf_path=source_pdf,
                output_dir=output_folder,
                document_id=document["document_id"],
                progress_callback=lambda event: connection.send(("progress", event)),
            )

        connection.send(("success", None))

    except BaseException as error:
        try:
            connection.send(("error", f"{type(error).__name__}: {error}"))
        except (BrokenPipeError, EOFError, OSError):
            pass
        raise
    finally:
        connection.close()


def _stop_worker(worker):
    """Give a completed worker time to exit, then clean up a lingering process."""
    worker.join(WORKER_SHUTDOWN_GRACE_SECONDS)
    if worker.is_alive():
        print("[WORKER] Extraction returned; stopping lingering worker process.")
        worker.terminate()
        worker.join(WORKER_SHUTDOWN_GRACE_SECONDS)
    if worker.is_alive():
        print("[WORKER] Terminate did not stop worker; escalating to kill.")
        worker.kill()
        worker.join()


def _validate_docling_artifacts(project_root, selected_documents):
    """Use the Docling extractor's canonical validator for every selected PDF."""
    from src.ingestion.docling_extractor import validate_extraction_artifacts

    invalid = []
    for document in selected_documents:
        source_pdf = Path(project_root) / "data" / document["path"]
        folder = source_pdf.parent.parent / "staging" / document["document_id"]
        if not validate_extraction_artifacts(folder, source_pdf):
            invalid.append(document["document_id"])
    if invalid:
        raise RuntimeError(
            "Docling artifacts failed canonical validation for: " + ", ".join(invalid)
        )


def _validate_rapidocr_artifacts(project_root, selected_documents):
    """Validate RapidOCR artifacts using its own schema."""
    invalid = []

    for document in selected_documents:
        source_pdf = Path(project_root) / "data" / document["path"]
        folder = (
            source_pdf.parent.parent
            / "staging"
            / document["document_id"]
            / "rapidocr_pilot"
        )

        markdown_file = folder / "document.md"
        json_file = folder / "document.json"
        manifest_file = folder / "figure_manifest.json"

        try:
            if not markdown_file.is_file() or not markdown_file.read_text(
                encoding="utf-8"
            ).strip():
                raise ValueError("document.md is missing or empty")

            with json_file.open("r", encoding="utf-8") as file:
                document_json = json.load(file)

            if document_json.get("schema") != "batman.rapidocr-extraction.v1":
                raise ValueError("document.json has an invalid RapidOCR schema")

            if document_json.get("document_id") != document["document_id"]:
                raise ValueError("RapidOCR document ID mismatch")

            if document_json.get("source_file") != source_pdf.name:
                raise ValueError("RapidOCR source filename mismatch")

            pages = document_json.get("pages")
            if not isinstance(pages, list) or not pages:
                raise ValueError("RapidOCR pages are missing")

            if document_json.get("page_count") != len(pages):
                raise ValueError("RapidOCR page count mismatch")

            for page in pages:
                image_path = folder / page.get("image", "")
                if not image_path.is_file() or image_path.stat().st_size == 0:
                    raise ValueError(
                        f"Missing or empty page image: {page.get('image')}"
                    )

            with manifest_file.open("r", encoding="utf-8") as file:
                manifest = json.load(file)

            if manifest.get("document_id") != document["document_id"]:
                raise ValueError("RapidOCR manifest document ID mismatch")

            if manifest.get("engine") != "RapidOCR":
                raise ValueError("RapidOCR manifest engine mismatch")

            if not isinstance(manifest.get("pages"), list):
                raise ValueError("RapidOCR manifest pages are invalid")

        except (OSError, AttributeError, TypeError, UnicodeError,
                json.JSONDecodeError, ValueError) as error:
            invalid.append(f"{document['document_id']}: {error}")

    if invalid:
        raise RuntimeError(
            "RapidOCR artifacts failed validation: " + "; ".join(invalid)
        )


def _mark_selected_documents_raw(project_root, registry, selected_documents,
                                 engine="docling", attempt_status="failed", error=None):
    """Keep lifecycle status RAW and synchronize attempt metadata after interruption."""
    latest = registry
    for document in selected_documents:
        latest = _update_document_processing_state(
            project_root, document, engine, attempt_status,
            lifecycle_status="RAW", error=error,
        )
    return latest


def _run_isolated_worker(
    worker_target,
    worker_args,
    worker_name,
    timeout_seconds,
):
    """Run an extraction worker with a deadline and break-glass termination."""
    context = get_context("spawn")
    parent_connection, child_connection = context.Pipe(duplex=False)

    worker = context.Process(
        target=worker_target,
        args=(child_connection, *worker_args),
        name=worker_name,
    )

    worker.start()
    child_connection.close()

    deadline = time.monotonic() + timeout_seconds
    message = None

    while time.monotonic() < deadline:
        if parent_connection.poll(POLL_INTERVAL_SECONDS):
            received = parent_connection.recv()

            if received[0] == "progress":
                from src.ui.blic.services.progress_service import publish
                publish(received[1])
                continue

            message = received
            break

        if not worker.is_alive():
            if parent_connection.poll(1.0):
                received = parent_connection.recv()

                if received[0] == "progress":
                    from src.ui.blic.services.progress_service import publish
                    publish(received[1])
                    continue

                message = received
            break

    if message and message[0] == "success":
        parent_connection.close()
        _stop_worker(worker)
        return False

    if message and message[0] == "error":
        parent_connection.close()
        worker.join(WORKER_SHUTDOWN_GRACE_SECONDS)
        if worker.is_alive():
            worker.terminate()
            worker.join()
        raise RuntimeError(f"{worker_name} failed: {message[1]}")

    if worker.is_alive():
        print(
            f"[BREAK-GLASS] No result received within "
            f"{timeout_seconds} seconds. Terminating worker."
        )
        worker.terminate()
        worker.join(WORKER_SHUTDOWN_GRACE_SECONDS)

        if worker.is_alive():
            print("[BREAK-GLASS] Worker did not stop; killing process.")
            worker.kill()
            worker.join()

        parent_connection.close()
        return True

    parent_connection.close()
    raise RuntimeError(
        f"{worker_name} exited without a result "
        f"(exit code {worker.exitcode})."
    )


def run_pipeline(
    pilot_mode=None,
    pilot_documents=None,
    project_root=PROJECT_ROOT,
    extraction_engine="docling",
):
    from src.config.pilot_documents import PILOT_MODE, PILOT_DOCUMENTS
    from src.ingestion.document_scanner import scan_documents
    from src.ingestion.docling_extractor import select_documents
    from src.ingestion.chunk_builder import build_chunks
    from src.ui.blic.services.progress_service import publish

    def emit(stage, status, **details):
        publish({"stage": stage, "status": status, **details})

    extraction_engine = str(extraction_engine).strip().lower()
    if extraction_engine not in SUPPORTED_ENGINES:
        raise ValueError(
            f"Unsupported extraction engine: {extraction_engine!r}. "
            f"Choose one of: {', '.join(sorted(SUPPORTED_ENGINES))}"
        )

    project_root = Path(project_root)

    if pilot_mode is None:
        pilot_mode = PILOT_MODE
    if pilot_documents is None:
        pilot_documents = PILOT_DOCUMENTS

    print("\n" + "=" * 60)
    print("BATMAN KNOWLEDGE INGESTION PIPELINE")
    print("=" * 60)
    print(f"Extraction engine: {extraction_engine}")

    print("\n[STAGE 1] DOCUMENT SCANNER")
    emit("scanner", "started")
    registry = scan_documents(project_root / "data")
    emit("scanner", "completed", registered=len(registry))
    print(f"Registered documents: {len(registry)}")

    selected_documents = select_documents(
        registry,
        pilot_mode,
        pilot_documents,
    )
    print(f"Documents selected: {len(selected_documents)}")

    emit(
        "extraction", "started",
        engine=extraction_engine,
        selected=len(selected_documents),
    )
    print(f"\n[STAGE 2] {extraction_engine.upper()} EXTRACTION")

    if extraction_engine == "docling":
        extraction_timed_out = _run_isolated_worker(
            worker_target=_docling_worker,
            worker_args=(
                registry,
                pilot_mode,
                pilot_documents,
                project_root,
            ),
            worker_name="batman-docling-worker",
            timeout_seconds=DOCLING_TIMEOUT_SECONDS,
        )
    else:
        documents_to_extract = []

        for document in selected_documents:
            source_pdf = project_root / "data" / document["path"]
            staging_root = (
                source_pdf.parent.parent / "staging" / document["document_id"]
            )
            rapidocr_folder = staging_root / "rapidocr_pilot"

            if rapidocr_folder.is_dir() and any(rapidocr_folder.iterdir()):
                try:
                    _validate_rapidocr_artifacts(project_root, [document])
                except Exception as error:
                    _mark_selected_documents_raw(
                        project_root, registry, [document],
                        engine="rapidocr", attempt_status="failed",
                        error=f"{type(error).__name__}: {error}",
                    )
                    raise

                print(
                    f"[REUSE] {document['document_id']}: "
                    "existing RapidOCR artifacts validated"
                )
            else:
                documents_to_extract.append(document)

        if documents_to_extract:
            for document in documents_to_extract:
                _update_document_processing_state(
                    project_root, document, "rapidocr", "running",
                    lifecycle_status="RAW",
                )

            try:
                extraction_timed_out = _run_isolated_worker(
                    worker_target=_rapidocr_worker,
                    worker_args=(documents_to_extract, project_root),
                    worker_name="batman-rapidocr-worker",
                    timeout_seconds=RAPIDOCR_TIMEOUT_SECONDS,
                )
            except Exception as error:
                emit(
                    "extraction", "failed",
                    engine="rapidocr",
                    document_ids=[
                        item["document_id"] for item in documents_to_extract
                    ],
                    error=f"{type(error).__name__}: {error}",
                )
                _mark_selected_documents_raw(
                    project_root, registry, documents_to_extract,
                    engine="rapidocr", attempt_status="failed",
                    error=f"{type(error).__name__}: {error}",
                )
                raise
        else:
            extraction_timed_out = False
    if extraction_timed_out:
        emit(
            "extraction", "timeout",
            engine=extraction_engine,
            selected=len(selected_documents),
        )
        print(f"[STAGE 2] {extraction_engine} stopped by break-glass timeout.")
        print("[STAGE 3] Chunk Builder not started.")

        _mark_selected_documents_raw(
            project_root, registry, selected_documents,
            engine=extraction_engine, attempt_status="failed",
            error=f"Extraction worker exceeded {DOCLING_TIMEOUT_SECONDS if extraction_engine == 'docling' else RAPIDOCR_TIMEOUT_SECONDS} seconds",
        )

        emit(
            "verification", "completed_with_errors",
            registered=len(registry),
            selected=len(selected_documents),
            chunked=0,
            reason="extraction_timeout",
        )

        return {
            "registered": len(registry),
            "selected": len(selected_documents),
            "chunked": 0,
            "skipped": len(selected_documents),
            "extraction_engine": extraction_engine,
            "extraction_timed_out": True,
            "indexing": {
                "documents_indexed": 0,
                "chunks_indexed": 0,
                "failed": [],
                "skipped": [],
                "not_run": True,
            },
        }

    emit(
        "extraction", "completed",
        engine=extraction_engine,
        selected=len(selected_documents),
    )

    if extraction_engine == "docling":
        registry_file = project_root / "data" / "document_registry.json"
        with registry_file.open("r", encoding="utf-8") as file:
            registry = json.load(file)

        _validate_docling_artifacts(project_root, selected_documents)
    else:
        try:
            _validate_rapidocr_artifacts(project_root, selected_documents)
        except Exception as error:
            _mark_selected_documents_raw(
                project_root, registry, selected_documents,
                engine="rapidocr", attempt_status="failed",
                error=f"{type(error).__name__}: {error}",
            )
            raise
        for document in selected_documents:
            registry = _update_document_processing_state(
                project_root, document, "rapidocr", "completed",
                lifecycle_status="EXTRACTED",
            )

    print("\n[STAGE 3] SEMANTIC CHUNK BUILDER")
    chunked = 0
    skipped = 0
    chunked_document_ids = []

    for document in selected_documents:
        document_id = document["document_id"]
        emit("chunking", "document_started", document_id=document_id)
        source_pdf = project_root / "data" / document["path"]
        staging_folder = source_pdf.parent.parent / "staging" / document_id
        if extraction_engine == "rapidocr":
            staging_folder = staging_folder / "rapidocr_pilot"

        document_json = staging_folder / "document.json"
        if not document_json.is_file():
            print(f"[SKIPPED] {document_id}: document.json missing")
            skipped += 1
            emit("chunking", "document_skipped", document_id=document_id,
                 reason="document.json missing")
            continue

        chunks = build_chunks(
            staging_folder,
            engine=extraction_engine,
        )

        if not chunks:
            print(f"[SKIPPED] {document_id}: no chunks produced")
            skipped += 1
            emit("chunking", "document_skipped", document_id=document_id,
                 reason="no chunks produced")
            continue

        print(f"[CHUNKED] {document_id}: {len(chunks)} chunks")
        emit("chunking", "document_completed",
             document_id=document_id, chunks=len(chunks))
        chunked += 1
        chunked_document_ids.append(document_id)

    emit("chunking", "completed", chunked=chunked, skipped=skipped)
    print("\n[STAGE 4] EMBEDDING AND VECTOR INDEXING")

    emit("indexing", "started", documents=len(chunked_document_ids))
    indexing_summary = {
        "documents_indexed": 0,
        "chunks_indexed": 0,
        "failed": [],
        "skipped": [],
    }

    if chunked_document_ids:
        try:
            from src.ingestion.create_vector_db import index_documents

            indexing_summary = index_documents(
                chunked_document_ids,
                progress_callback=emit,
            )
            emit(
                "indexing", "completed",
                documents_indexed=indexing_summary["documents_indexed"],
                chunks_indexed=indexing_summary["chunks_indexed"],
                failed=len(indexing_summary["failed"]),
                skipped=len(indexing_summary["skipped"]),
            )

        except Exception as error:
            indexing_summary["error"] = f"{type(error).__name__}: {error}"
            emit("indexing", "failed", error=indexing_summary["error"])
            print(f"[STAGE 4 FAILED] {indexing_summary['error']}")
    else:
        print("[INFO] No successfully chunked documents to index.")
        emit(
            "indexing", "skipped",
            documents=0,
            reason="No successfully chunked documents to index",
        )

    print(f"Documents indexed     : {indexing_summary['documents_indexed']}")
    print(f"Chunks indexed        : {indexing_summary['chunks_indexed']}")
    print(f"Indexing failures     : {len(indexing_summary['failed'])}")
    print(f"Indexing skips        : {len(indexing_summary['skipped'])}")

    if indexing_summary.get("error"):
        print(f"Indexing error        : {indexing_summary['error']}")

    print("\n" + "=" * 60)
    print("PIPELINE SUMMARY")
    print("=" * 60)
    print(f"Registered documents : {len(registry)}")
    print(f"Documents selected   : {len(selected_documents)}")
    print(f"Documents chunked    : {chunked}")
    print(f"Documents skipped    : {skipped}")
    print(f"Extraction engine    : {extraction_engine}")

    indexing_failed = bool(
        indexing_summary.get("error") or indexing_summary.get("failed")
    )
    if indexing_failed:
        print("PIPELINE COMPLETED WITH ERRORS")
        emit("verification", "completed_with_errors",
             registered=len(registry), selected=len(selected_documents),
             chunked=chunked)
    else:
        print("PIPELINE COMPLETE")
        emit("verification", "completed",
             registered=len(registry), selected=len(selected_documents),
             chunked=chunked)

    return {
        "registered": len(registry),
        "selected": len(selected_documents),
        "chunked": chunked,
        "skipped": skipped,
        "extraction_engine": extraction_engine,
        "extraction_timed_out": False,
        "indexing": indexing_summary,
    }


def main():
    parser = argparse.ArgumentParser(
        description="Run the Batman Student knowledge ingestion pipeline."
    )
    parser.add_argument(
        "--engine",
        choices=sorted(SUPPORTED_ENGINES),
        default="docling",
        help="Extraction engine to use (default: docling).",
    )
    args = parser.parse_args()

    run_pipeline(extraction_engine=args.engine)


if __name__ == "__main__":
    main()
