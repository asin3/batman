"""Normalize RapidOCR extraction output for Batman text processing."""

import json
import re
from pathlib import Path


HEADING_PATTERNS = [
    r"^(UNIT|CHAPTER)\s+\d+\b",
    r"^EXERCISE\s+\d+\b",
    r"^SOLVED\s+EXAMPLES$",
    r"^UNSOLVED\s+EXAMPLES$",
    r"^REVIEW\s+EXERCISE\b",
    r"^SUMMARY$",
    r"^KEY\s+POINTS$",
]

WATERMARK_PATTERN = re.compile(
    r"^scanned\s+with\s+.*scanner$",
    re.IGNORECASE,
)


def load_document(document_json):
    with Path(document_json).open("r", encoding="utf-8") as f:
        document = json.load(f)

    if document.get("schema") != "batman.rapidocr-extraction.v1":
        raise ValueError("Unsupported RapidOCR document schema")

    return document


def _looks_like_heading(text):
    text = re.sub(r"\s+", " ", text).strip()

    if not text or len(text) > 120:
        return False

    if WATERMARK_PATTERN.match(text):
        return False

    if re.fullmatch(r"[\d\s.,:;()\-]+", text):
        return False

    if re.search(r"[=<>≤≥∈∉⇒±×÷√∑]", text):
        return False

    if re.match(r"^[([]?\s*[a-d]\s*[)\].]", text, re.IGNORECASE):
        return False

    if any(re.match(pattern, text, re.IGNORECASE)
           for pattern in HEADING_PATTERNS):
        return True

    words = text.split()

    if len(words) < 2 or len(words) > 14:
        return False

    letters = [c for c in text if c.isalpha()]

    if len(letters) < 8:
        return False

    # All-uppercase headings.
    if all(c.isupper() for c in letters):
        return True

    # Title case headings: most words begin with uppercase letters.
    capitalized = sum(
        1 for word in words
        if word and word[0].isupper()
    )

    if capitalized / len(words) >= 0.70:
        return True

    return False


def get_content_texts(document):
    normalized = []

    for page in document.get("pages", []):
        page_number = page.get("page_number")

        for block in page.get("text_blocks", []):
            text = (block.get("text") or "").strip()

            if not text:
                continue

            normalized.append({
                "id": block.get("block_id"),
                "label": (
                    "section_header"
                    if _looks_like_heading(text)
                    else "text"
                ),
                "text": text,
                "page": page_number,
                "bbox_pixels": block.get("bbox_pixels"),
                "confidence": block.get("confidence"),
            })

    return normalized
