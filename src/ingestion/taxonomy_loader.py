"""
Batman Student

Module:
taxonomy_loader.py

Purpose:
Load and validate the configurable academic taxonomy.

Responsibilities:
- Load config/taxonomy.json
- Validate schema and taxonomy values
- Expose approved taxonomy data

Does not:
- Create or modify folders
- Scan documents
- Modify document metadata
"""

import json
import re

from src.config.paths import TAXONOMY_FILE


SCHEMA_VERSION = 1

SLUG_PATTERN = re.compile(r"^[a-z0-9]+(?:_[a-z0-9]+)*$")


def _validate_slug(value, location):
    if not isinstance(value, str) or not SLUG_PATTERN.fullmatch(value):
        raise ValueError(
            f"Invalid taxonomy slug at {location}: {value!r}"
        )


def _validate_unique_list(values, location, allow_empty=False):
    if not isinstance(values, list):
        raise ValueError(f"{location} must be a list.")

    if not allow_empty and not values:
        raise ValueError(f"{location} cannot be empty.")

    seen = set()

    for value in values:
        _validate_slug(value, location)

        if value in seen:
            raise ValueError(
                f"Duplicate taxonomy value in {location}: {value}"
            )

        seen.add(value)


def validate_taxonomy(data):
    if not isinstance(data, dict):
        raise ValueError("Taxonomy root must be a JSON object.")

    if data.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(
            f"Unsupported taxonomy schema version: "
            f"{data.get('schema_version')!r}"
        )

    boards = data.get("boards")

    if not isinstance(boards, dict) or not boards:
        raise ValueError("Taxonomy must contain at least one Board.")

    for board, details in boards.items():
        _validate_slug(board, "boards")

        if not isinstance(details, dict):
            raise ValueError(f"Board '{board}' must contain an object.")

        if "classes" not in details or "subjects" not in details:
            raise ValueError(
                f"Board '{board}' must define classes and subjects."
            )

        _validate_unique_list(
            details["classes"],
            f"boards.{board}.classes",
            allow_empty=True,
        )

        _validate_unique_list(
            details["subjects"],
            f"boards.{board}.subjects",
            allow_empty=True,
        )

    if "source_categories" not in data:
        raise ValueError("Missing source_categories.")

    _validate_unique_list(
        data["source_categories"],
        "source_categories",
    )

    return True


def load_taxonomy():
    if not TAXONOMY_FILE.is_file():
        raise FileNotFoundError(
            f"Taxonomy configuration not found: {TAXONOMY_FILE}"
        )

    try:
        with TAXONOMY_FILE.open("r", encoding="utf-8") as file:
            data = json.load(file)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"Invalid taxonomy JSON: {exc}"
        ) from exc

    validate_taxonomy(data)
    return data


def get_boards():
    return list(load_taxonomy()["boards"].keys())


def get_classes(board):
    taxonomy = load_taxonomy()
    board_data = taxonomy["boards"].get(board)

    if board_data is None:
        raise ValueError(f"Unknown Board: {board}")

    return list(board_data["classes"])


def get_subjects(board):
    taxonomy = load_taxonomy()
    board_data = taxonomy["boards"].get(board)

    if board_data is None:
        raise ValueError(f"Unknown Board: {board}")

    return list(board_data["subjects"])


def get_source_categories():
    return list(load_taxonomy()["source_categories"])
