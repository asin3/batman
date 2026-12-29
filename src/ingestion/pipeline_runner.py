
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
from src.config.paths import DATA_DIR


PROJECT_ROOT = Path(__file__).resolve().parents[2]

def _resolve_data_root(project_root):
    """Resolve environment data root while preserving explicit test roots."""
    root = Path(project_root).resolve()
    if root == PROJECT_ROOT.resolve():
        return DATA_DIR
    return root / "data"



DOCLING_TIMEOUT_SECONDS = 600
RAPIDOCR_TIMEOUT_SECONDS = 14400
RAPIDOCR_INACTIVITY_TIMEOUT_SECONDS = 600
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
    source_pdf = _resolve_data_root(project_root) / document["path"]
    registry_file = _resolve_data_root(project_root) / "document_registry.json"
    metadata_file = source_pdf.parent / "metadata.json"
    registry = json.loads(registry_file.read_text(encoding="utf-8"))
    document_id = document["document_id"]

    version_id = document.get("version_id")
    if version_id and version_id != "V001":
        from src.ui.blic.services.version_service import (
            update_version_processing_state,
        )

        version_status = {
            "running": "PROCESSING",
            "completed": "EXTRACTED",
            "failed": "FAILED",
        }.get(attempt_status)

        if version_status is None:
            raise ValueError(f"Unsupported version attempt status: {attempt_status}")

        update_version_processing_state(
            document_id,
            version_id,
            status=version_status,
            engine=engine,
            error=error,
        )
        document["version_status"] = version_status
        return registry

    metadata = json.loads(metadata_file.read_text(encoding="utf-8"))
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


from datetime import datetime


def _rapidocr_worker(connection, selected_documents, project_root, retry_pages_by_document=None):
    """Run RapidOCR extraction in an isolated process."""
    try:
        from src.ingestion.rapidocr_extractor import extract_pdf

        for document in selected_documents:
            source_pdf = _resolve_data_root(project_root) / document["path"]
            from src.ingestion.artifact_paths import get_document_staging_root
            staging_root = get_document_staging_root(
                source_pdf,
                document["document_id"],
                document.get("version_id"),
            )
            output_folder = staging_root / "rapidocr_pilot"

            # Do not overwrite or mix artifacts from an earlier extraction.
            protected_artifacts = [
                staging_root / "document.json",
                staging_root / "document.md",
                staging_root / "figure_manifest.json",
                staging_root / "pages",
                staging_root / "figures",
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

            # Preserve existing artifacts before resume or selective page retry.
            if output_folder.is_dir() and any(output_folder.iterdir()):
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
                backup_prefix = (
                    "rapidocr_pilot_page_retry_backup"
                    if retry_requested
                    else "rapidocr_pilot_incomplete_backup"
                )
                recovery_backup = staging_root / f"{backup_prefix}_{timestamp}"
                output_folder.rename(recovery_backup)
                print(
                    f"[RECOVERY] Preserved existing artifacts: "
                    f"{recovery_backup}"
                )

            extract_pdf(
                pdf_path=source_pdf,
                output_dir=output_folder,
                document_id=document["document_id"],
                progress_callback=lambda event: connection.send(("progress", event)),
                retry_pages=(retry_pages_by_document or {}).get(document["document_id"]),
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
        source_pdf = _resolve_data_root(project_root) / document["path"]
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
        source_pdf = _resolve_data_root(project_root) / document["path"]
        from src.ingestion.artifact_paths import get_document_staging_root
        folder = (
            get_document_staging_root(
                source_pdf,
                document["document_id"],
                document.get("version_id"),
            )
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

            # PHASE3_MANIFEST_GATE
            manifest_pages = manifest["pages"]
            if manifest.get("page_count") != len(pages):
                raise ValueError("RapidOCR manifest page count mismatch")
            if len(manifest_pages) != len(pages):
                raise ValueError("RapidOCR manifest/document page total mismatch")

            expected_numbers = list(range(1, len(pages) + 1))
            document_numbers = [item.get("page_number") for item in pages]
            manifest_numbers = [item.get("page_number") for item in manifest_pages]
            if document_numbers != expected_numbers:
                raise ValueError("RapidOCR document pages are missing or out of order")
            if manifest_numbers != expected_numbers:
                raise ValueError("RapidOCR manifest pages are missing or out of order")

            for page, manifest_page in zip(pages, manifest_pages):
                if manifest_page.get("file") != page.get("image"):
                    raise ValueError(
                        f"RapidOCR manifest image mismatch on page {page.get('page_number')}"
                    )
                if manifest_page.get("status") != "COMPLETED":
                    raise ValueError(
                        f"RapidOCR page {page.get('page_number')} is not completed"
                    )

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
    inactivity_timeout_seconds=None,
):
    """Run an isolated worker with total-runtime and optional inactivity limits."""
    context = get_context("spawn")
    parent_connection, child_connection = context.Pipe(duplex=False)

    worker = context.Process(
        target=worker_target,
        args=(child_connection, *worker_args),
        name=worker_name,
    )

    worker.start()
    child_connection.close()

    started_at = time.monotonic()
    deadline = started_at + timeout_seconds
    last_progress_at = started_at
    message = None
    timeout_reason = None

    try:
        while True:
            now = time.monotonic()

            if now >= deadline:
                timeout_reason = (
                    f"maximum runtime of {timeout_seconds} seconds exceeded"
                )
                break

            if (
                inactivity_timeout_seconds is not None
                and now - last_progress_at >= inactivity_timeout_seconds
            ):
                timeout_reason = (
                    f"no progress received for "
                    f"{inactivity_timeout_seconds} seconds"
                )
                break

            wait_seconds = min(
                POLL_INTERVAL_SECONDS,
                deadline - now,
            )
            if inactivity_timeout_seconds is not None:
                wait_seconds = min(
                    wait_seconds,
                    max(0.01, inactivity_timeout_seconds - (now - last_progress_at)),
                )

            if parent_connection.poll(wait_seconds):
                try:
                    received = parent_connection.recv()
                except EOFError:
                    received = None

                if received is not None and received[0] == "progress":
                    last_progress_at = time.monotonic()
                    from src.ui.blic.services.progress_service import publish
                    publish(received[1])
                    continue

                if received is not None:
                    message = received
                    break

            if not worker.is_alive():
                if parent_connection.poll(0.2):
                    try:
                        received = parent_connection.recv()
                    except EOFError:
                        received = None

                    if received is not None and received[0] == "progress":
                        last_progress_at = time.monotonic()
                        from src.ui.blic.services.progress_service import publish
                        publish(received[1])
                        continue

                    if received is not None:
                        message = received
                break

        if message and message[0] == "success":
            _stop_worker(worker)
            return False

        if message and message[0] == "error":
            worker.join(WORKER_SHUTDOWN_GRACE_SECONDS)
            if worker.is_alive():
                worker.terminate()
                worker.join()
            raise RuntimeError(f"{worker_name} failed: {message[1]}")

        if worker.is_alive():
            print(
                f"[BREAK-GLASS] {worker_name}: {timeout_reason or 'worker did not return a result'}. "
                "Terminating worker."
            )
            worker.terminate()
            worker.join(WORKER_SHUTDOWN_GRACE_SECONDS)

            if worker.is_alive():
                print("[BREAK-GLASS] Worker did not stop; killing process.")
                worker.kill()
                worker.join()

            if inactivity_timeout_seconds is not None and timeout_reason and "no progress" in timeout_reason:
                raise TimeoutError(f"{worker_name}: {timeout_reason}")

            return True

        raise RuntimeError(
            f"{worker_name} exited without a result "
            f"(exit code {worker.exitcode})."
        )
    finally:
        parent_connection.close()


def run_pipeline(
    pilot_mode=None,
    pilot_documents=None,
    project_root=PROJECT_ROOT,
    extraction_engine="docling",
    document_overrides=None,
    retry_pages_by_document=None,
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
    if document_overrides is None:
        registry = scan_documents(_resolve_data_root(project_root))
    else:
        registry_file = _resolve_data_root(project_root) / "document_registry.json"
        with registry_file.open("r", encoding="utf-8") as file:
            registry = json.load(file)
    emit("scanner", "completed", registered=len(registry))
    print(f"Registered documents: {len(registry)}")

    if document_overrides is not None:
        if not isinstance(document_overrides, list) or not document_overrides:
            raise ValueError("document_overrides must be a non-empty list")

        registry_by_id = {}
        for item in registry:
            registry_by_id.setdefault(item.get("document_id"), []).append(item)

        selected_documents = []
        seen_ids = set()
        for override in document_overrides:
            document_id = override.get("document_id")
            version_id = override.get("version_id")
            if not document_id or document_id in seen_ids:
                raise ValueError("Invalid or duplicate version override ID")
            if not version_id or version_id == "V001" or not override.get("path"):
                raise ValueError("A replacement override requires a version ID and source path")
            if len(registry_by_id.get(document_id, [])) != 1:
                raise ValueError(
                    f"{document_id}: expected exactly one logical registry record"
                )
            selected_documents.append(override)
            seen_ids.add(document_id)
    else:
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
            source_pdf = _resolve_data_root(project_root) / document["path"]
            from src.ingestion.artifact_paths import get_document_staging_root
            staging_root = get_document_staging_root(
                source_pdf,
                document["document_id"],
                document.get("version_id"),
            )
            rapidocr_folder = staging_root / "rapidocr_pilot"

            retry_requested = bool(
                (retry_pages_by_document or {}).get(document["document_id"])
            )

            if retry_requested:
                documents_to_extract.append(document)
            elif rapidocr_folder.is_dir() and any(rapidocr_folder.iterdir()):
                try:
                    _validate_rapidocr_artifacts(project_root, [document])
                except Exception as error:
                    print(
                        f"[RECOVERY] {document['document_id']}: "
                        f"incomplete RapidOCR artifacts; checkpoint recovery "
                        f"will be attempted ({type(error).__name__}: {error})"
                    )
                    documents_to_extract.append(document)
                else:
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
                    worker_args=(
                        documents_to_extract,
                        project_root,
                        retry_pages_by_document,
                    ),
                    worker_name="batman-rapidocr-worker",
                    timeout_seconds=RAPIDOCR_TIMEOUT_SECONDS,
                    inactivity_timeout_seconds=RAPIDOCR_INACTIVITY_TIMEOUT_SECONDS,
                )
            except TimeoutError as error:
                extraction_timed_out = True
                extraction_timeout_reason = (
                    f"{type(error).__name__}: {error}"
                )
                _mark_selected_documents_raw(
                    project_root, registry, documents_to_extract,
                    engine="rapidocr", attempt_status="failed",
                    error=extraction_timeout_reason,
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
            error=(
                extraction_timeout_reason
                if extraction_engine == "rapidocr"
                and "extraction_timeout_reason" in locals()
                else f"Extraction worker exceeded "
                     f"{DOCLING_TIMEOUT_SECONDS if extraction_engine == 'docling' else RAPIDOCR_TIMEOUT_SECONDS} seconds"
            ),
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
        registry_file = _resolve_data_root(project_root) / "document_registry.json"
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
        source_pdf = _resolve_data_root(project_root) / document["path"]
        from src.ingestion.artifact_paths import get_document_staging_root
        staging_folder = get_document_staging_root(
            source_pdf,
            document_id,
            document.get("version_id"),
        )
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

            versioned_documents = [
                document for document in selected_documents
                if document.get("version_id")
                and document.get("version_id") != "V001"
                and document["document_id"] in chunked_document_ids
            ]

            if versioned_documents:
                indexing_summary = index_documents(
                    chunked_document_ids,
                    progress_callback=emit,
                    document_overrides=versioned_documents,
                )
            else:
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
