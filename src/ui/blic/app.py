import json
from pathlib import Path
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
)
from src.ui.blic.services.upload_service import upload_pdfs

STATIC_DIR = Path(__file__).parent / "static"

app = FastAPI(
    title="BLIC - Batman Local Ingestion Console",
    description="Local backend for managing Batman document ingestion.",
    version="0.1.0",
)


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

@app.get("/")
def blic_home():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
def health_check():
    return {
        "status": "healthy",
        "service": "BLIC",
        "version": "0.1.0",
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


class RamBaanRequest(BaseModel):
    selected_document_ids: list[str]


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


@app.post("/api/ram-baan/run")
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
