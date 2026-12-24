"""Batman Student — Docling Extractor.

Extraction status is written only after artifact validation. Lifecycle status
continues to follow ADR-007; attempt state is recorded under ``processing``.
"""

import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
REGISTRY_FILE = PROJECT_ROOT / "data" / "document_registry.json"


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _atomic_write_json(path, data):
    """Write JSON through a same-directory temporary file and atomic replace."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent)
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(data, file, indent=4, ensure_ascii=False)
            file.write("\n")
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary_name, path)
    except Exception:
        try:
            os.unlink(temporary_name)
        except FileNotFoundError:
            pass
        raise


def load_registry(registry_file=REGISTRY_FILE):
    with Path(registry_file).open("r", encoding="utf-8") as file:
        registry = json.load(file)
    if not isinstance(registry, list):
        raise ValueError("Document registry must be a JSON list")
    return registry


def save_registry(registry, registry_file=REGISTRY_FILE):
    _atomic_write_json(registry_file, registry)


def select_documents(registry, pilot_mode, pilot_documents):
    if not pilot_mode:
        return list(registry)
    selected_ids = set(pilot_documents)
    return [item for item in registry if item.get("document_id") in selected_ids]


def create_converter():
    from docling.document_converter import DocumentConverter, PdfFormatOption
    from docling.datamodel.pipeline_options import PdfPipelineOptions
    from docling.datamodel.base_models import InputFormat

    pipeline_options = PdfPipelineOptions()
    pipeline_options.document_timeout = 300
    pipeline_options.generate_picture_images = True
    pipeline_options.generate_page_images = False
    pipeline_options.images_scale = 1.0
    pipeline_options.layout_batch_size = 1
    pipeline_options.ocr_batch_size = 1
    return DocumentConverter(
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options)}
    )


def export_figures(doc, document, output_folder):
    """Export pictures; retain explicit retry records for failed exports."""
    from docling_core.types.doc import PictureItem

    output_folder = Path(output_folder)
    figures_folder = output_folder / "figures"
    figures_folder.mkdir(parents=True, exist_ok=True)
    manifest, skipped = [], []

    for element, _level in doc.iterate_items():
        if not isinstance(element, PictureItem):
            continue
        figure_id = f"FIG{len(manifest) + 1:06d}"
        provenance = getattr(element, "prov", None) or []
        page = provenance[0].page_no if provenance else None
        try:
            image = element.get_image(doc)
            if image is None:
                raise ValueError("Docling returned no image")
            filename = f"{figure_id}.png"
            image.save(figures_folder / filename)
            manifest.append({
                "figure_id": figure_id,
                "document_id": document["document_id"],
                "docling_picture": element.self_ref,
                "page": page,
                "caption": None,
                "file": filename,
                "status": "COMPLETED",
            })
        except Exception as error:
            reason = f"{type(error).__name__}: {error}"
            skipped.append({"figure_id": figure_id, "reason": reason})
            manifest.append({
                "figure_id": figure_id,
                "document_id": document["document_id"],
                "docling_picture": getattr(element, "self_ref", None),
                "page": page,
                "caption": None,
                "file": None,
                "status": "RETRY_QUEUED",
                "reason": reason,
                "retry_count": 0,
            })

    _atomic_write_json(output_folder / "figure_manifest.json", manifest)
    print(f"Pictures Found : {len(manifest)}")
    print(f"Pictures Saved : {sum(x['status'] == 'COMPLETED' for x in manifest)}")
    print(f"Pictures Skipped : {len(skipped)}")
    if skipped:
        print("\nFigure retry queue")
        for item in skipped:
            print(f"{item['figure_id']} -> {item['reason']}")
    return manifest


def _metadata_record(metadata_file, document_id):
    metadata_file = Path(metadata_file)
    if not metadata_file.is_file():
        raise FileNotFoundError(f"Source metadata file missing: {metadata_file}")
    with metadata_file.open("r", encoding="utf-8") as file:
        metadata = json.load(file)
    if not isinstance(metadata, list):
        raise ValueError(f"Source metadata must be a JSON list: {metadata_file}")
    matches = [x for x in metadata if x.get("document_id") == document_id]
    if len(matches) != 1:
        raise ValueError(
            f"Expected exactly one source metadata record for {document_id}; found {len(matches)}"
        )
    return metadata, matches[0]


def _update_document_state(registry, document, source_pdf, registry_file,
                           attempt_status, lifecycle_status=None, error=None):
    """Update registry and source metadata by document_id, with rollback on write failure."""
    document_id = document["document_id"]
    matches = [x for x in registry if x.get("document_id") == document_id]
    if len(matches) != 1:
        raise ValueError(
            f"Expected exactly one registry record for {document_id}; found {len(matches)}"
        )
    metadata_file = Path(source_pdf).parent / "metadata.json"
    metadata, metadata_item = _metadata_record(metadata_file, document_id)
    registry_item = matches[0]
    old_registry = json.loads(json.dumps(registry_item))
    old_metadata_item = json.loads(json.dumps(metadata_item))

    processing = {
        "engine": "docling",
        "status": attempt_status,
        "updated_at": _now(),
        "artifact_folder": f"../staging/{document_id}",
    }
    if error:
        processing["error"] = error
    if attempt_status == "completed":
        processing["processed_at"] = _now()

    if lifecycle_status is not None:
        registry_item["status"] = lifecycle_status
        metadata_item["status"] = lifecycle_status
    registry_item["processing"] = dict(processing)
    metadata_item["processing"] = dict(processing)

    try:
        # Source metadata first; registry is committed only after it succeeds.
        _atomic_write_json(metadata_file, metadata)
        _atomic_write_json(registry_file, registry)
    except Exception:
        registry_item.clear()
        registry_item.update(old_registry)
        metadata_item.clear()
        metadata_item.update(old_metadata_item)
        try:
            _atomic_write_json(metadata_file, metadata)
        except Exception:
            pass
        raise


def validate_extraction_artifacts(output_folder, source_pdf):
    """Validate required Docling artifacts and every completed figure reference."""
    output_folder = Path(output_folder)
    source_pdf = Path(source_pdf)
    markdown_file = output_folder / "document.md"
    json_file = output_folder / "document.json"
    manifest_file = output_folder / "figure_manifest.json"

    try:
        if not source_pdf.is_file():
            return False
        markdown = markdown_file.read_text(encoding="utf-8").strip()
        if not markdown:
            return False
        document_data = json.loads(json_file.read_text(encoding="utf-8"))
        if not isinstance(document_data, dict) or not document_data:
            return False
        origin = document_data.get("origin") or {}
        if origin.get("filename") != source_pdf.name:
            print(
                f"[INVALID] document.json source mismatch: expected {source_pdf.name!r}, "
                f"got {origin.get('filename')!r}"
            )
            return False
        figure_data = json.loads(manifest_file.read_text(encoding="utf-8"))
        if not isinstance(figure_data, list):
            return False

        seen_ids = set()
        for entry in figure_data:
            if not isinstance(entry, dict):
                return False
            figure_id = entry.get("figure_id")
            if not figure_id or figure_id in seen_ids:
                return False
            seen_ids.add(figure_id)
            if entry.get("status") == "COMPLETED":
                filename = entry.get("file")
                if not filename or Path(filename).name != filename:
                    return False
                figure_path = output_folder / "figures" / filename
                if not figure_path.is_file() or figure_path.stat().st_size == 0:
                    return False
            elif entry.get("status") == "RETRY_QUEUED":
                if entry.get("file") is not None or not entry.get("reason"):
                    return False
            else:
                return False
        return True
    except (OSError, UnicodeError, json.JSONDecodeError, TypeError, ValueError):
        return False


def extract_documents(registry=None, pilot_mode=None, pilot_documents=None,
                      project_root=PROJECT_ROOT):
    """Extract selected PDFs; status is committed only after validation."""
    from src.config.pilot_documents import PILOT_MODE, PILOT_DOCUMENTS

    project_root = Path(project_root).resolve()
    registry_file = project_root / "data" / "document_registry.json"
    if registry is None:
        registry = load_registry(registry_file)
    if pilot_mode is None:
        pilot_mode = PILOT_MODE
    if pilot_documents is None:
        pilot_documents = PILOT_DOCUMENTS

    selected_documents = select_documents(registry, pilot_mode, pilot_documents)
    print("\n" + "=" * 60)
    print("DOCLING EXTRACTOR")
    print("=" * 60)
    print(f"Mode                 : {'PILOT' if pilot_mode else 'FULL'}")
    print(f"Documents Selected   : {len(selected_documents)}")
    for document in selected_documents:
        print(f"{document.get('document_id')} | {document.get('subject')} | {document.get('file')}")
    if not selected_documents:
        print("No documents selected.")
        return registry

    # Import/initialize Docling only when there is work to do.
    converter = create_converter()

    for document in selected_documents:
        document_id = document["document_id"]
        source_pdf = project_root / "data" / document["path"]
        output_folder = source_pdf.parent.parent / "staging" / document_id
        output_folder.mkdir(parents=True, exist_ok=True)

        # A valid existing extraction is resumable; mere file existence is not.
        if validate_extraction_artifacts(output_folder, source_pdf):
            _update_document_state(
                registry, document, source_pdf, registry_file,
                attempt_status="completed", lifecycle_status="EXTRACTED",
            )
            print(f"[SKIPPED] {document_id} — existing artifacts validated")
            continue

        # Keep ADR-007 lifecycle status at RAW while recording the attempt state.
        _update_document_state(
            registry, document, source_pdf, registry_file,
            attempt_status="running", lifecycle_status="RAW",
        )
        print(f"[PROCESSING] {document_id}")

        try:
            result = converter.convert(str(source_pdf))
            doc = result.document
            export_figures(doc, document, output_folder)

            markdown_tmp = output_folder / "document.md.tmp"
            json_tmp = output_folder / "document.json.tmp"
            markdown_tmp.write_text(doc.export_to_markdown(), encoding="utf-8")
            json_tmp.write_text(doc.model_dump_json(indent=2), encoding="utf-8")
            os.replace(markdown_tmp, output_folder / "document.md")
            os.replace(json_tmp, output_folder / "document.json")

            if not validate_extraction_artifacts(output_folder, source_pdf):
                raise RuntimeError(
                    f"Extraction artifacts failed validation for {document_id}"
                )

            _update_document_state(
                registry, document, source_pdf, registry_file,
                attempt_status="completed", lifecycle_status="EXTRACTED",
            )
            print(f"[DONE] {document_id}")

        except Exception as error:
            # Keep the ADR lifecycle status RAW; record the failed attempt.
            try:
                _update_document_state(
                    registry, document, source_pdf, registry_file,
                    attempt_status="failed", lifecycle_status="RAW",
                    error=f"{type(error).__name__}: {error}",
                )
            except Exception as status_error:
                print(f"[STATUS UPDATE ERROR] {document_id}: {status_error}")
            raise

    print("\n" + "=" * 60)
    print("DOCLING EXTRACTOR COMPLETE")
    print("=" * 60)
    return registry


def main():
    registry = extract_documents()
    print(f"Registry Documents : {len(registry)}")
    print("READY")


if __name__ == "__main__":
    main()
