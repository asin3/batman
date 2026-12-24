import json
from pathlib import Path

from src.knowledge.document_adapter import (
    load_document as load_docling,
    get_content_texts as get_docling_texts,
)
from src.knowledge.rapidocr_document_adapter import (
    load_document as load_rapidocr,
    get_content_texts as get_rapidocr_texts,
)


RAPIDOCR_MAX_CHUNK_LENGTH = 1800


def create_chunk(chunk_id, heading, content, page, label,
                 parent, children, source_objects):
    return {
        "id": chunk_id,
        "heading": heading,
        "content": content,
        "page": page,
        "label": label,
        "parent": parent,
        "children": children,
        "source_objects": source_objects,
        "figure_refs": [],
        "table_refs": [],
    }


def _build_rapidocr_chunks(lines, max_content_length):
    chunks = []
    current_heading = "Document"
    current_page = None
    buffer = []
    source_buffer = []

    def flush():
        nonlocal buffer, source_buffer

        if not buffer:
            return

        chunks.append(create_chunk(
            f"CHUNK{len(chunks) + 1:06d}",
            current_heading,
            "\n".join(buffer),
            current_page,
            "text",
            None,
            [],
            source_buffer.copy()
        ))

        buffer = []
        source_buffer = []

    for item in lines:
        text = (item.get("text") or "").strip()

        if not text:
            continue

        page = item.get("page")

        if current_page is None:
            current_page = page

        if page != current_page:
            flush()
            current_page = page
            current_heading = "Document"

        if item.get("label") == "section_header":
            flush()
            current_heading = text

        projected_length = (
            sum(len(part) for part in buffer)
            + max(0, len(buffer) - 1)
            + len(text)
            + (1 if buffer else 0)
        )

        if buffer and projected_length > max_content_length:
            flush()

        buffer.append(text)

        if item.get("id") is not None:
            source_buffer.append(item["id"])

    flush()
    return chunks


def build_chunks(staging_folder, min_content_length=30, engine="docling"):
    staging_folder = Path(staging_folder)
    document_json = staging_folder / "document.json"
    output_file = staging_folder / "chunks.json"

    if not document_json.is_file():
        raise FileNotFoundError(document_json)

    if engine == "rapidocr":
        document = load_rapidocr(document_json)
        lines = get_rapidocr_texts(document)

        chunks = _build_rapidocr_chunks(
            lines,
            RAPIDOCR_MAX_CHUNK_LENGTH
        )

    elif engine == "docling":
        document = load_docling(document_json)
        lines = get_docling_texts(document)

        chunks = []
        current_heading = "Document"
        current_page = None
        buffer = []
        source_buffer = []

        for item in lines:
            if item["label"] == "section_header":
                content = "\n".join(buffer).strip()

                if len(content) >= min_content_length:
                    chunks.append(create_chunk(
                        f"CHUNK{len(chunks) + 1:06d}",
                        current_heading, content, current_page,
                        item["label"], None, [], source_buffer.copy()
                    ))

                buffer = []
                source_buffer = []
                current_heading = item["text"]
                current_page = item["page"]
                continue

            buffer.append(item["text"])
            source_buffer.append(item["id"])

        content = "\n".join(buffer).strip()

        if len(content) >= min_content_length:
            chunks.append(create_chunk(
                f"CHUNK{len(chunks) + 1:06d}",
                current_heading, content, current_page,
                "section_header", None, [], source_buffer.copy()
            ))

    else:
        raise ValueError(f"Unsupported engine: {engine}")

    output_file.write_text(
        json.dumps(chunks, indent=4, ensure_ascii=False),
        encoding="utf-8",
    )

    return chunks


def main():
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("staging_folder")
    parser.add_argument("--engine", choices=["docling", "rapidocr"],
                        default="docling")
    args = parser.parse_args()

    chunks = build_chunks(args.staging_folder, engine=args.engine)
    print(f"Engine: {args.engine}")
    print(f"Chunks Created: {len(chunks)}")


if __name__ == "__main__":
    main()
