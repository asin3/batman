import json
from pathlib import Path
from functools import wraps
import threading
from queue import Empty

from fastapi import FastAPI, HTTPException, File, Form, UploadFile
from fastapi.responses import StreamingResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from src.ui.blic.services.progress_service import publish, subscribe, unsubscribe
from src.ui.blic.services.taxonomy_service import get_taxonomy_options
from src.ui.blic.services.document_service import get_pending_documents
from src.ui.blic.services.folder_service import (
    preview_destination,
    create_destination,
    preview_dynamic_destination,
    create_dynamic_destination,
)
from src.ui.blic.services.upload_service import upload_pdfs, upload_pdfs_dynamic
from src.config.paths import APP_ENV

STATIC_DIR = Path(__file__).parent / "static"

app = FastAPI(
    title="BLIC - Batman Local Ingestion Console",
    description="Local backend for managing Batman document ingestion.",
    version="0.1.0",
)


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


_RAM_BAAN_EXECUTION_LOCK = threading.Lock()


def _guard_ram_baan_execution(function):
    @wraps(function)
    def wrapped(*args, **kwargs):
        if not _RAM_BAAN_EXECUTION_LOCK.acquire(blocking=False):
            raise HTTPException(
                status_code=409,
                detail="Another Ram Baan execution is already running. "
                       "Wait for it to finish before starting another.",
            )
        try:
            return function(*args, **kwargs)
        finally:
            _RAM_BAAN_EXECUTION_LOCK.release()
    return wrapped


@app.get("/")
def blic_home():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
def health_check():
    return {
        "status": "healthy",
        "service": "BLIC",
        "version": "0.1.0",
        "environment": APP_ENV,
    }



@app.get("/api/taxonomy")
def taxonomy_options():
    return get_taxonomy_options()



@app.get("/api/documents/pending")
def pending_documents():
    return {
        "documents": get_pending_documents()
    }



@app.get("/api/progress/events")
def progress_events():
    subscriber = subscribe()

    def stream():
        try:
            while True:
                try:
                    event = subscriber.get(timeout=15)
                    yield f"data: {json.dumps(event)}\n\n"
                except Empty:
                    yield ": keep-alive\n\n"
        finally:
            unsubscribe(subscriber)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )




class FolderSelectionRequest(BaseModel):
    board: str
    grade: str
    subject: str
    category: str


class FolderCreateRequest(FolderSelectionRequest):
    confirm: bool = False


@app.post("/api/folders/preview")
def folder_preview(request: FolderSelectionRequest):
    try:
        result = preview_destination(
            request.board, request.grade,
            request.subject, request.category,
        )
        return {
            "path": str(result["path"]),
            "exists": result["exists"],
        }
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@app.post("/api/folders/create")
def folder_create(request: FolderCreateRequest):
    if request.confirm is not True:
        raise HTTPException(
            status_code=400,
            detail="Folder creation requires explicit confirmation.",
        )

    try:
        result = create_destination(
            request.board, request.grade,
            request.subject, request.category,
            confirm=request.confirm,
        )
        return {
            "path": str(result["path"]),
            "created": result["created"],
        }
    except PermissionError as error:
        raise HTTPException(status_code=400, detail=str(error))
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@app.post("/api/documents/upload")
async def document_upload(
    board: str = Form(...),
    grade: str = Form(...),
    subject: str = Form(...),
    category: str = Form(...),
    files: list[UploadFile] = File(...),
):
    try:
        return await upload_pdfs(
            uploads=files,
            board=board,
            grade=grade,
            subject=subject,
            category=category,
        )
    except FileExistsError as error:
        raise HTTPException(status_code=409, detail=str(error))
    except PermissionError as error:
        raise HTTPException(status_code=400, detail=str(error))
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))



class DynamicFolderSelectionRequest(BaseModel):
    education_type: str
    authority: str
    academic_details: dict
    category: str


class DynamicFolderCreateRequest(DynamicFolderSelectionRequest):
    confirm: bool = False


@app.post("/api/folders/dynamic/preview")
def dynamic_folder_preview(request: DynamicFolderSelectionRequest):
    try:
        result = preview_dynamic_destination(
            request.education_type, request.authority,
            request.academic_details, request.category,
        )
        return {"path": str(result["path"]), "exists": result["exists"]}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@app.post("/api/folders/dynamic/create")
def dynamic_folder_create(request: DynamicFolderCreateRequest):
    if request.confirm is not True:
        raise HTTPException(
            status_code=400,
            detail="Folder creation requires explicit confirmation.",
        )
    try:
        result = create_dynamic_destination(
            request.education_type, request.authority,
            request.academic_details, request.category,
            confirm=True,
        )
        return {"path": str(result["path"]), "created": result["created"]}
    except (ValueError, PermissionError) as error:
        raise HTTPException(status_code=400, detail=str(error))


@app.post("/api/documents/upload/dynamic")
async def dynamic_document_upload(
    education_type: str = Form(...),
    authority: str = Form(...),
    academic_details: str = Form(...),
    category: str = Form(...),
    files: list[UploadFile] = File(...),
):
    try:
        details = json.loads(academic_details)
        if not isinstance(details, dict):
            raise ValueError("Academic details must be a JSON object.")

        return await upload_pdfs_dynamic(
            uploads=files,
            education_type=education_type,
            authority=authority,
            academic_details=details,
            category=category,
        )
    except json.JSONDecodeError as error:
        raise HTTPException(status_code=400, detail="Invalid academic_details JSON.")
    except FileExistsError as error:
        raise HTTPException(status_code=409, detail=str(error))
    except PermissionError as error:
        raise HTTPException(status_code=400, detail=str(error))
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


class RamBaanRequest(BaseModel):
    selected_document_ids: list[str]


class RamBaanPageRetryRequest(BaseModel):
    document_id: str
    page_number: int


@app.post("/api/ram-baan/preview")
def preview_ram_baan(request: RamBaanRequest):
    selected_ids = [item.strip() for item in request.selected_document_ids]

    if not selected_ids or any(not item for item in selected_ids):
        raise HTTPException(
            status_code=400,
            detail="At least one valid document ID must be selected.",
        )

    if len(selected_ids) != len(set(selected_ids)):
        raise HTTPException(
            status_code=400,
            detail="Duplicate document IDs are not allowed.",
        )

    from src.ingestion.ram_baan import run, _load_registry

    known_ids = {
        item.get("document_id")
        for item in _load_registry()
    }
    unknown_ids = [item for item in selected_ids if item not in known_ids]

    if unknown_ids:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown document IDs: {', '.join(unknown_ids)}",
        )

    documents = []
    skipped = []

    for document_id in selected_ids:
        report = run(execute=False, document_id=document_id)
        documents.extend(report.get("documents", []))
        skipped.extend(report.get("skipped", []))

    return {
        "mode": "preview",
        "selected_total": len(selected_ids),
        "documents": documents,
        "skipped": skipped,
        "overall_status": "PREVIEW",
    }


@app.post("/api/ram-baan/retry-page")
@_guard_ram_baan_execution
def retry_ram_baan_page(request: RamBaanPageRetryRequest):
    document_id = request.document_id.strip()
    page_number = request.page_number

    if not document_id:
        raise HTTPException(status_code=400, detail="document_id is required.")
    if isinstance(page_number, bool) or page_number < 1:
        raise HTTPException(
            status_code=400,
            detail="page_number must be a positive 1-based page number.",
        )

    from src.ingestion.ram_baan import run, _load_registry

    record = next(
        (item for item in _load_registry()
         if item.get("document_id") == document_id),
        None,
    )
    if record is None:
        raise HTTPException(status_code=404, detail=f"Unknown document ID: {document_id}")

    processing = record.get("processing") or {}
    if (
        record.get("status") != "RAW"
        or str(processing.get("engine", "")).lower() != "rapidocr"
        or str(processing.get("status", "")).lower() not in {"failed", "running"}
    ):
        raise HTTPException(
            status_code=409,
            detail="Page retry requires a failed or interrupted RapidOCR document in RAW status.",
        )

    publish({
        "stage": "ram_baan_page_retry",
        "status": "started",
        "document_id": document_id,
        "page_number": page_number,
        "engine": "rapidocr",
    })

    try:
        report = run(
            execute=True,
            document_id=document_id,
            retry_page=page_number,
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    except Exception as error:
        publish({
            "stage": "ram_baan_page_retry",
            "status": "failed",
            "document_id": document_id,
            "page_number": page_number,
            "error": str(error),
        })
        raise HTTPException(
            status_code=500,
            detail=f"Page retry failed: {type(error).__name__}: {error}",
        )

    publish({
        "stage": "ram_baan_page_retry",
        "status": "completed",
        "document_id": document_id,
        "page_number": page_number,
        "overall_status": report.get("overall_status"),
    })
    return {
        "operation": "retry_page",
        "document_id": document_id,
        "page_number": page_number,
        "report": report,
    }


@app.post("/api/ram-baan/resume")
@_guard_ram_baan_execution
def resume_ram_baan(request: RamBaanRequest):
    selected_ids = [item.strip() for item in request.selected_document_ids]

    if not selected_ids or any(not item for item in selected_ids):
        raise HTTPException(status_code=400, detail="Select at least one valid document ID.")
    if len(selected_ids) != len(set(selected_ids)):
        raise HTTPException(status_code=400, detail="Duplicate document IDs are not allowed.")

    from src.ingestion.ram_baan import run, _load_registry

    registry = _load_registry()
    records = {item.get("document_id"): item for item in registry}
    unknown_ids = [item for item in selected_ids if item not in records]
    if unknown_ids:
        raise HTTPException(status_code=404, detail=f"Unknown document IDs: {', '.join(unknown_ids)}")

    not_resumable = []
    for document_id in selected_ids:
        record = records[document_id]
        processing = record.get("processing") or {}
        eligible = (
            record.get("status") == "RAW"
            and processing.get("engine") == "rapidocr"
            and processing.get("status") in {"failed", "running"}
        )
        if not eligible:
            not_resumable.append(document_id)

    if not_resumable:
        raise HTTPException(
            status_code=409,
            detail=(
                "Resume is currently limited to interrupted or failed RapidOCR documents. "
                f"Not eligible: {', '.join(not_resumable)}"
            ),
        )

    publish({
        "stage": "ram_baan_resume",
        "status": "started",
        "selected": len(selected_ids),
        "engine": "rapidocr",
    })

    results = []
    for document_id in selected_ids:
        publish({
            "stage": "ram_baan_resume",
            "status": "document_started",
            "document_id": document_id,
            "engine": "rapidocr",
        })
        try:
            report = run(execute=True, document_id=document_id)
            results.append(report)
            publish({
                "stage": "ram_baan_resume",
                "status": "document_completed",
                "document_id": document_id,
                "outcome": report.get("overall_status"),
            })
        except Exception as error:
            results.append({
                "document_id": document_id,
                "overall_status": "FAILED",
                "error": f"{type(error).__name__}: {error}",
            })
            publish({
                "stage": "ram_baan_resume",
                "status": "document_failed",
                "document_id": document_id,
                "error": str(error),
            })

    failed = sum(int(item.get("failed_count", 0) or 0) for item in results)
    statuses = {item.get("overall_status") for item in results}
    if "COMPLETED_WITH_ERRORS" in statuses or failed or "FAILED" in statuses:
        overall_status = "COMPLETED_WITH_ERRORS"
    elif "COMPLETED_WITH_INCOMPLETE_DOCUMENTS" in statuses:
        overall_status = "COMPLETED_WITH_INCOMPLETE_DOCUMENTS"
    elif statuses == {"COMPLETED"}:
        overall_status = "COMPLETED"
    else:
        overall_status = "COMPLETED_WITH_ERRORS"

    publish({
        "stage": "ram_baan_resume",
        "status": "completed",
        "selected": len(selected_ids),
        "overall_status": overall_status,
    })
    return {
        "operation": "resume",
        "engine": "rapidocr",
        "selected": len(selected_ids),
        "overall_status": overall_status,
        "documents": results,
    }


@app.post("/api/ram-baan/run")
@_guard_ram_baan_execution
def run_ram_baan(request: RamBaanRequest):
    selected_ids = [item.strip() for item in request.selected_document_ids]

    if not selected_ids or any(not item for item in selected_ids):
        raise HTTPException(
            status_code=400,
            detail="At least one valid document ID must be selected.",
        )

    if len(selected_ids) != len(set(selected_ids)):
        raise HTTPException(
            status_code=400,
            detail="Duplicate document IDs are not allowed.",
        )

    from src.ingestion.ram_baan import run, _load_registry

    known_ids = {
        item.get("document_id")
        for item in _load_registry()
    }
    unknown_ids = [item for item in selected_ids if item not in known_ids]

    if unknown_ids:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown document IDs: {', '.join(unknown_ids)}",
        )

    publish({
        "stage": "ram_baan",
        "status": "started",
        "selected": len(selected_ids),
    })

    results = []

    for document_id in selected_ids:
        publish({
            "stage": "ram_baan",
            "status": "document_started",
            "document_id": document_id,
        })

        try:
            report = run(execute=True, document_id=document_id)
            results.append(report)

            publish({
                "stage": "ram_baan",
                "status": "document_completed",
                "document_id": document_id,
                "outcome": report["overall_status"],
            })

        except Exception as error:
            results.append({
                "document_id": document_id,
                "overall_status": "FAILED",
                "error": f"{type(error).__name__}: {error}",
            })

            publish({
                "stage": "ram_baan",
                "status": "document_failed",
                "document_id": document_id,
                "error": str(error),
            })

    failed = sum(
        int(item.get("failed_count", 0) or 0)
        for item in results
    )

    statuses = {item.get("overall_status") for item in results}

    if "COMPLETED_WITH_ERRORS" in statuses or failed:
        overall_status = "COMPLETED_WITH_ERRORS"
    elif "COMPLETED_WITH_INCOMPLETE_DOCUMENTS" in statuses:
        overall_status = "COMPLETED_WITH_INCOMPLETE_DOCUMENTS"
    elif statuses == {"COMPLETED"}:
        overall_status = "COMPLETED"
    else:
        overall_status = "COMPLETED_WITH_ERRORS"

    publish({
        "stage": "ram_baan",
        "status": "completed",
        "selected": len(selected_ids),
        "failed": failed,
        "overall_status": overall_status,
    })

    return {
        "selected": len(selected_ids),
        "failed": failed,
        "overall_status": overall_status,
        "documents": results,
    }


class ResetDocumentsRequest(BaseModel):
    selected_document_ids: list[str]
    confirm: bool = False


@app.post("/api/documents/reset")
def reset_documents(request: ResetDocumentsRequest):
    if request.confirm is not True:
        raise HTTPException(
            status_code=400,
            detail="Document Reset requires explicit confirmation.",
        )

    selected_ids = [item.strip() for item in request.selected_document_ids]
    if not selected_ids or any(not item for item in selected_ids):
        raise HTTPException(
            status_code=400,
            detail="Select at least one valid document ID.",
        )
    if len(selected_ids) != len(set(selected_ids)):
        raise HTTPException(
            status_code=400,
            detail="Duplicate document IDs are not allowed.",
        )

    from src.ui.blic.services.reset_service import reset_document

    results = []
    for document_id in selected_ids:
        try:
            results.append(reset_document(document_id))
        except Exception as error:
            results.append({
                "document_id": document_id,
                "status": "FAILED",
                "error": f"{type(error).__name__}: {error}",
            })

    failed = sum(1 for item in results if item.get("status") == "FAILED")
    return {
        "operation": "reset",
        "selected": len(selected_ids),
        "reset_count": len(results) - failed,
        "failed_count": failed,
        "results": results,
    }


# Phase 2 Step 3 — Document Library
from src.ui.blic.services.library_service import get_document_library


@app.get("/api/documents/library")
def document_library():
    try:
        documents = get_document_library()
        return {
            "success": True,
            "count": len(documents),
            "documents": documents,
        }
    except Exception as exc:
        return {
            "success": False,
            "error": str(exc),
            "documents": [],
        }


# Phase 2 Step 3 — Versioned Replacement Upload
from fastapi import File, UploadFile
from src.ui.blic.services.replacement_service import upload_replacement


@app.post("/api/documents/{document_id}/replace")
def replace_document_version(
    document_id: str,
    file: UploadFile = File(...),
):
    try:
        version = upload_replacement(document_id, file)
        return {
            "success": True,
            "document_id": document_id,
            "version": version,
            "message": "Replacement uploaded as a candidate. Active version unchanged.",
        }
    except Exception as exc:
        return {
            "success": False,
            "document_id": document_id,
            "error": str(exc),
        }

@app.post("/api/documents/{document_id}/versions/{version_id}/process")
@_guard_ram_baan_execution
def process_document_version(document_id: str, version_id: str):
    """Process one replacement version without changing the active version."""
    from src.config.paths import APP_ENV
    if APP_ENV != "DEV":
        raise PermissionError("Replacement version processing is DEV-only")

    from src.ingestion.ram_baan import run
    try:
        result = run(
            execute=True,
            document_id=document_id,
            version_id=version_id,
        )
        return {"success": True, "result": result}
    except Exception as error:
        return {
            "success": False,
            "document_id": document_id,
            "version_id": version_id,
            "error": f"{type(error).__name__}: {error}",
        }

# Phase 2 Step 4 — Version activation and rollback APIs
from src.ui.blic.services.version_service import (
    activate_document_version,
    rollback_document_version,
)

@app.post("/api/documents/{document_id}/versions/{version_id}/activate")
def activate_document_version_api(document_id: str, version_id: str):
    try:
        return {"success": True, **activate_document_version(document_id, version_id)}
    except Exception as exc:
        return {"success": False, "error": str(exc)}

@app.post("/api/documents/{document_id}/versions/{version_id}/rollback")
def rollback_document_version_api(document_id: str, version_id: str):
    try:
        return {"success": True, **rollback_document_version(document_id, version_id)}
    except Exception as exc:
        return {"success": False, "error": str(exc)}
