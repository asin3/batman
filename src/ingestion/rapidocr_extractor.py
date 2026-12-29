"""RapidOCR extractor with durable page-level checkpoints and resume support."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _as_list(value: Any) -> list:
    if value is None:
        return []
    if hasattr(value, "tolist"):
        return value.tolist()
    return list(value)


def _atomic_write_json(path: Path, data: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent)
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(data, file, indent=2, ensure_ascii=False)
            file.write("\n")
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, path)
    except Exception:
        Path(temporary).unlink(missing_ok=True)
        raise


def _atomic_write_text(path: Path, content: str) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent)
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            file.write(content)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, path)
    except Exception:
        Path(temporary).unlink(missing_ok=True)
        raise


def _source_fingerprint(pdf_path: Path) -> dict:
    stat = pdf_path.stat()
    digest = hashlib.sha256()
    with pdf_path.open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(block)
    return {
        "source_file": pdf_path.name,
        "source_size": stat.st_size,
        "source_sha256": digest.hexdigest(),
    }


def _load_or_create_checkpoint(
    checkpoint_dir: Path,
    pdf_path: Path,
    document_id: str,
    render_scale: float,
    page_count: int,
) -> dict:
    checkpoint_dir.mkdir(parents=True, exist_ok=True)
    checkpoint_file = checkpoint_dir / "checkpoint.json"

    identity = {
        "schema": "batman.rapidocr-checkpoint.v1",
        "document_id": document_id,
        **_source_fingerprint(pdf_path),
        "render_scale": render_scale,
        "page_count": page_count,
    }

    if checkpoint_file.exists():
        checkpoint = json.loads(checkpoint_file.read_text(encoding="utf-8"))
        for key, value in identity.items():
            if checkpoint.get(key) != value:
                raise ValueError(
                    f"Checkpoint identity mismatch for {key}. "
                    "Preserving checkpoint; refusing unsafe resume."
                )
        completed_pages = checkpoint.get("completed_pages")
        if not isinstance(completed_pages, list):
            raise ValueError("Checkpoint completed_pages is invalid")

        if (
            any(
                isinstance(number, bool)
                or not isinstance(number, int)
                or number < 1
                or number > page_count
                for number in completed_pages
            )
            or len(completed_pages) != len(set(completed_pages))
        ):
            raise ValueError("Checkpoint completed_pages is invalid")
    else:
        checkpoint = {**identity, "completed_pages": []}
        _atomic_write_json(checkpoint_file, checkpoint)

    return checkpoint


def _load_valid_page(checkpoint_dir: Path, page_number: int) -> dict | None:
    page_file = checkpoint_dir / "page_records" / f"page_{page_number:04d}.json"
    if not page_file.is_file():
        return None

    try:
        record = json.loads(page_file.read_text(encoding="utf-8"))
        page = record["page"]
        # PHASE3_CHECKPOINT_INTEGRITY
        image_path = (checkpoint_dir / page["image"]).resolve()
        checkpoint_root = checkpoint_dir.resolve()
        if checkpoint_root not in image_path.parents:
            return None
        if page["page_number"] != page_number:
            return None
        if not image_path.is_file() or image_path.stat().st_size == 0:
            return None
        expected_hash = page.get("image_sha256")
        if not isinstance(expected_hash, str) or not expected_hash:
            return None
        digest = hashlib.sha256(image_path.read_bytes()).hexdigest()
        if digest != expected_hash:
            return None
        if not isinstance(page.get("text_blocks"), list):
            return None
        if not isinstance(record.get("markdown_lines"), list):
            return None
        return record
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
        return None


def _extract_to_checkpoint(
    pdf_path: Path,
    checkpoint_dir: Path,
    document_id: str,
    render_scale: float,
    progress_callback=None,
    retry_pages=None,
) -> dict:
    import pypdfium2 as pdfium
    from rapidocr import RapidOCR

    pages_dir = checkpoint_dir / "pages"
    records_dir = checkpoint_dir / "page_records"
    pages_dir.mkdir(parents=True, exist_ok=True)
    records_dir.mkdir(parents=True, exist_ok=True)

    extraction_started = time.monotonic()
    pdf = pdfium.PdfDocument(str(pdf_path))
    try:
        page_count = len(pdf)
        requested_retry_pages = set(retry_pages or [])
        if any(
            isinstance(number, bool)
            or not isinstance(number, int)
            or number < 1
            or number > page_count
            for number in requested_retry_pages
        ):
            raise ValueError(
                f"retry_pages must contain page numbers from 1 to {page_count}"
            )

        checkpoint = _load_or_create_checkpoint(
            checkpoint_dir, pdf_path, document_id, render_scale, page_count
        )

        valid_records = {}
        for page_number in range(1, page_count + 1):
            record = _load_valid_page(checkpoint_dir, page_number)
            if record is not None and page_number not in requested_retry_pages:
                valid_records[page_number] = record

        completed = sorted(valid_records)
        checkpoint["completed_pages"] = completed
        _atomic_write_json(checkpoint_dir / "checkpoint.json", checkpoint)

        print(
            f"[RESUME] {document_id}: "
            f"{len(completed)}/{page_count} pages already complete"
        )

        ocr = RapidOCR()

        for page_index in range(page_count):
            page_number = page_index + 1

            if page_number in valid_records:
                if progress_callback:
                    progress_callback({
                        "stage": "ocr",
                        "document_id": document_id,
                        "current_page": page_number,
                        "total_pages": page_count,
                        "status": "already_completed",
                        "elapsed_seconds": round(time.monotonic() - extraction_started, 2),
                        "checkpoint_available": True,
                        "recovery_eligible": True,
                    })
                continue

            bitmap = pdf[page_index].render(scale=render_scale)
            image = bitmap.to_pil().convert("RGB")

            image_name = f"page_{page_number:04d}.png"
            image_relative = f"pages/{image_name}"
            image_path = pages_dir / image_name
            temporary_image = pages_dir / f".{image_name}.tmp"

            image.save(temporary_image, format="PNG")
            os.replace(temporary_image, image_path)

            result = ocr(image)
            boxes = _as_list(getattr(result, "boxes", None))
            texts = _as_list(getattr(result, "txts", None))
            scores = _as_list(getattr(result, "scores", None))

            blocks = []
            page_lines = []

            for index, text in enumerate(texts):
                text = str(text).strip()
                if not text:
                    continue

                raw_box = boxes[index] if index < len(boxes) else None
                box = _as_list(raw_box) if raw_box is not None else None
                score = float(scores[index]) if index < len(scores) else None

                blocks.append({
                    "block_id": (
                        f"{document_id}-P{page_number:04d}-"
                        f"T{len(blocks) + 1:04d}"
                    ),
                    "text": text,
                    "bbox_pixels": box,
                    "confidence": score,
                })
                page_lines.append(text)

            page = {
                "page_number": page_number,
                "image": image_relative,
                "image_width": image.width,
                "image_height": image.height,
                "text_blocks": blocks,
                "text_block_count": len(blocks),
            }

            # Persist the complete OCR result before marking the page complete.
            page_record = {
                "page": page,
                "markdown_lines": page_lines,
            }
            page_record["page"]["image_sha256"] = hashlib.sha256(
                image_path.read_bytes()
            ).hexdigest()
            _atomic_write_json(
                records_dir / f"page_{page_number:04d}.json",
                page_record,
            )

            valid_records[page_number] = page_record
            checkpoint["completed_pages"] = sorted(valid_records)
            checkpoint["updated_at"] = datetime.now(timezone.utc).isoformat()
            _atomic_write_json(checkpoint_dir / "checkpoint.json", checkpoint)

            print(
                f"[PAGE {page_number}/{page_count}] "
                f"{len(blocks)} text blocks [SAVED]"
            )

            if progress_callback:
                progress_callback({
                    "stage": "ocr",
                    "document_id": document_id,
                    "current_page": page_number,
                    "total_pages": page_count,
                    "text_blocks": len(blocks),
                    "status": "completed_and_saved",
                    "elapsed_seconds": round(time.monotonic() - extraction_started, 2),
                    "checkpoint_available": True,
                    "recovery_eligible": True,
                })

        if len(valid_records) != page_count:
            raise RuntimeError(
                f"Checkpoint incomplete: {len(valid_records)}/{page_count} pages"
            )

        return {
            "page_count": page_count,
            "pages": [
                valid_records[number]["page"]
                for number in range(1, page_count + 1)
            ],
            "markdown_parts": [
                line
                for number in range(1, page_count + 1)
                for line in (
                    [f"## Page {number}", ""]
                    + valid_records[number]["markdown_lines"]
                    + [""]
                )
            ],
        }
    finally:
        pdf.close()


def _check_destination(output_dir: Path) -> None:
    protected_names = (
        "document.json",
        "document.md",
        "figure_manifest.json",
        "pages",
        "figures",
    )
    existing = [
        name for name in protected_names
        if (output_dir / name).exists()
    ]
    if existing:
        raise FileExistsError(
            f"Refusing to overwrite existing artifacts in {output_dir}: "
            + ", ".join(existing)
        )


def extract_pdf(
    pdf_path: Path,
    output_dir: Path,
    document_id: str,
    render_scale: float = 1.5,
    progress_callback=None,
    retry_pages=None,
) -> dict:
    pdf_path = Path(pdf_path).resolve()
    output_dir = Path(output_dir).resolve()

    if not pdf_path.is_file():
        raise FileNotFoundError(f"Source PDF not found: {pdf_path}")
    if render_scale <= 0:
        raise ValueError("render_scale must be greater than zero")
    if not document_id or not str(document_id).strip():
        raise ValueError("document_id is required")

    output_dir.mkdir(parents=True, exist_ok=True)
    _check_destination(output_dir)

    checkpoint_dir = output_dir.parent / f".{document_id}_rapidocr_checkpoint"

    extracted = _extract_to_checkpoint(
        pdf_path=pdf_path,
        checkpoint_dir=checkpoint_dir,
        document_id=document_id,
        render_scale=render_scale,
        progress_callback=progress_callback,
        retry_pages=retry_pages,
    )

    document = {
        "schema": "batman.rapidocr-extraction.v1",
        "document_id": document_id,
        "source_file": pdf_path.name,
        "source_path": str(pdf_path),
        "engine": "RapidOCR",
        "render_engine": "PDFium",
        "render_scale": render_scale,
        "extracted_at": datetime.now(timezone.utc).isoformat(),
        "page_count": extracted["page_count"],
        "pages": extracted["pages"],
    }

    manifest = {
        "document_id": document_id,
        "engine": "RapidOCR",
        "page_count": extracted["page_count"],
        "pages": [
            {
                "page_number": page["page_number"],
                "file": page["image"],
                "status": "COMPLETED",
            }
            for page in extracted["pages"]
        ],
    }

    temporary_dir = Path(tempfile.mkdtemp(
        prefix=f".{document_id}_rapidocr_publish_",
        dir=str(output_dir.parent),
    ))

    try:
        shutil.copytree(checkpoint_dir / "pages", temporary_dir / "pages")

        _atomic_write_json(temporary_dir / "document.json", document)
        _atomic_write_text(
            temporary_dir / "document.md",
            "\n".join(
                [f"# {pdf_path.stem}", "", f"Document ID: {document_id}", ""]
                + extracted["markdown_parts"]
            ).rstrip() + "\n",
        )
        _atomic_write_json(temporary_dir / "figure_manifest.json", manifest)

        for name in ("document.json", "document.md", "figure_manifest.json"):
            artifact = temporary_dir / name
            if not artifact.is_file() or artifact.stat().st_size == 0:
                raise RuntimeError(f"Invalid final artifact: {name}")

        _check_destination(output_dir)
        shutil.move(str(temporary_dir / "pages"), str(output_dir / "pages"))

        for name in ("document.json", "document.md", "figure_manifest.json"):
            shutil.move(str(temporary_dir / name), str(output_dir / name))

        print(
            f"[DONE] {document_id}: {document['page_count']} pages "
            f"-> {output_dir}"
        )
        return document
    finally:
        if temporary_dir.exists():
            shutil.rmtree(temporary_dir)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Extract scanned PDF text with resumable RapidOCR"
    )
    parser.add_argument("pdf", type=Path, help="Source PDF")
    parser.add_argument("output_dir", type=Path, help="Output folder")
    parser.add_argument("--document-id", required=True)
    parser.add_argument("--scale", type=float, default=1.5)
    args = parser.parse_args()

    extract_pdf(
        args.pdf,
        args.output_dir,
        args.document_id,
        args.scale,
    )


if __name__ == "__main__":
    main()
