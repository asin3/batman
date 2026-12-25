
"""RapidOCR extractor for Batman scanned PDF textbooks.

Extraction is performed in a temporary directory. Artifacts are published
only after successful extraction, and existing staging artifacts are
never overwritten.

Dependencies: pypdfium2, rapidocr, Pillow
"""

from __future__ import annotations

import argparse
import json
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


def _extract_to_directory(
    pdf_path: Path,
    output_dir: Path,
    document_id: str,
    render_scale: float,
    progress_callback=None,
) -> dict:
    import pypdfium2 as pdfium
    from rapidocr import RapidOCR

    output_dir.mkdir(parents=True, exist_ok=True)
    pages_dir = output_dir / "pages"
    pages_dir.mkdir(exist_ok=True)

    ocr = RapidOCR()
    pdf = pdfium.PdfDocument(str(pdf_path))
    page_records = []
    markdown_parts = [
        f"# {pdf_path.stem}",
        "",
        f"Document ID: {document_id}",
        "",
    ]

    try:
        page_count = len(pdf)

        for page_index in range(page_count):
            page_number = page_index + 1
            bitmap = pdf[page_index].render(scale=render_scale)
            image = bitmap.to_pil().convert("RGB")

            image_name = f"page_{page_number:04d}.png"
            image_path = pages_dir / image_name
            image.save(image_path, format="PNG")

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

            page_records.append({
                "page_number": page_number,
                "image": f"pages/{image_name}",
                "image_width": image.width,
                "image_height": image.height,
                "text_blocks": blocks,
                "text_block_count": len(blocks),
            })

            markdown_parts.extend([
                f"## Page {page_number}",
                "",
                *page_lines,
                "",
            ])

            print(f"[PAGE {page_number}/{page_count}] {len(blocks)} text blocks")
            if progress_callback is not None:
                progress_callback({
                    "stage": "ocr",
                    "document_id": document_id,
                    "current_page": page_number,
                    "total_pages": page_count,
                    "text_blocks": len(blocks),
                })

    finally:
        pdf.close()

    document = {
        "schema": "batman.rapidocr-extraction.v1",
        "document_id": document_id,
        "source_file": pdf_path.name,
        "source_path": str(pdf_path),
        "engine": "RapidOCR",
        "render_engine": "PDFium",
        "render_scale": render_scale,
        "extracted_at": datetime.now(timezone.utc).isoformat(),
        "page_count": len(page_records),
        "pages": page_records,
    }

    (output_dir / "document.json").write_text(
        json.dumps(document, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    (output_dir / "document.md").write_text(
        "\n".join(markdown_parts).rstrip() + "\n",
        encoding="utf-8",
    )

    manifest = {
        "document_id": document_id,
        "engine": "RapidOCR",
        "page_count": len(page_records),
        "pages": [
            {
                "page_number": page["page_number"],
                "file": page["image"],
                "status": "COMPLETED",
            }
            for page in page_records
        ],
    }

    (output_dir / "figure_manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    return document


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

    temp_dir = Path(tempfile.mkdtemp(
        prefix=f".{document_id}_rapidocr_",
        dir=str(output_dir.parent),
    ))

    try:
        document = _extract_to_directory(
            pdf_path=pdf_path,
            output_dir=temp_dir,
            document_id=document_id,
            render_scale=render_scale,
            progress_callback=progress_callback,
        )

        required_files = (
            "document.json",
            "document.md",
            "figure_manifest.json",
        )

        for name in required_files:
            artifact = temp_dir / name
            if not artifact.is_file() or artifact.stat().st_size == 0:
                raise RuntimeError(f"Extraction produced an invalid artifact: {name}")

        # Recheck immediately before publishing.
        _check_destination(output_dir)

        # Publish the page images first, then the three manifest/document files.
        shutil.move(str(temp_dir / "pages"), str(output_dir / "pages"))

        for name in required_files:
            shutil.move(str(temp_dir / name), str(output_dir / name))

        print(
            f"[DONE] {document_id}: {document['page_count']} pages "
            f"-> {output_dir}"
        )
        return document

    finally:
        if temp_dir.exists():
            shutil.rmtree(temp_dir)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Extract scanned PDF text with RapidOCR"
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

