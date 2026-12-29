"""Batman configurable taxonomy loader with v1/v2 compatibility."""

import json
import re

from src.config.paths import TAXONOMY_FILE

SLUG_PATTERN = re.compile(r"^[a-z0-9]+(?:_[a-z0-9]+)*$")
REQUIRED_EDUCATION_TYPES = {
    "school", "undergraduate", "postgraduate",
    "professional", "entrance_exams",
}


def _validate_slug(value, location):
    if not isinstance(value, str) or not SLUG_PATTERN.fullmatch(value):
        raise ValueError(f"Invalid taxonomy slug at {location}: {value!r}")


def _validate_list(values, location, allow_empty=False):
    if not isinstance(values, list) or (not allow_empty and not values):
        raise ValueError(f"Invalid or empty list: {location}")

    seen = set()
    for value in values:
        _validate_slug(value, location)
        if value in seen:
            raise ValueError(f"Duplicate value in {location}: {value}")
        seen.add(value)


def validate_taxonomy(data):
    if not isinstance(data, dict):
        raise ValueError("Taxonomy root must be an object.")

    version = data.get("schema_version")
    if version not in (1, 2):
        raise ValueError(f"Unsupported taxonomy schema version: {version!r}")

    _validate_list(data.get("source_categories"), "source_categories")

    boards = data.get("boards")
    if not isinstance(boards, dict) or not boards:
        raise ValueError("Legacy boards configuration must be retained.")

    for board, details in boards.items():
        _validate_slug(board, "boards")
        if not isinstance(details, dict):
            raise ValueError(f"Invalid Board configuration: {board}")
        _validate_list(details.get("classes"), f"boards.{board}.classes", True)
        _validate_list(details.get("subjects"), f"boards.{board}.subjects", True)

    if version == 1:
        return True

    education_types = data.get("education_types")
    if (
        not isinstance(education_types, dict)
        or set(education_types) != REQUIRED_EDUCATION_TYPES
    ):
        raise ValueError("All five approved Education Types are required.")

    for education_type, details in education_types.items():
        _validate_slug(education_type, "education_types")

        if not isinstance(details, dict):
            raise ValueError(f"Invalid Education Type: {education_type}")

        for field in ("label", "authority_label", "hierarchy", "authorities"):
            if field not in details:
                raise ValueError(f"Missing education_types.{education_type}.{field}")

        for field in ("label", "authority_label"):
            if not isinstance(details[field], str) or not details[field].strip():
                raise ValueError(f"Invalid {education_type}.{field}")

        hierarchy = details["hierarchy"]
        _validate_list(hierarchy, f"{education_type}.hierarchy")

        authorities = details["authorities"]
        if not isinstance(authorities, dict):
            raise ValueError(f"{education_type}.authorities must be an object.")

        for authority, authority_data in authorities.items():
            _validate_slug(authority, f"{education_type}.authorities")

            if not isinstance(authority_data, dict):
                raise ValueError(f"Invalid authority: {authority}")

            label = authority_data.get("label")
            if not isinstance(label, str) or not label.strip():
                raise ValueError(f"Invalid label for {authority}")

            for dimension in hierarchy:
                config_field = {
                    "class": "classes",
                    "subject": "subjects",
                }.get(dimension, dimension)

                if config_field not in authority_data:
                    raise ValueError(
                        f"Missing {education_type}.{authority}.{config_field}"
                    )

                _validate_list(
                    authority_data[config_field],
                    f"{education_type}.{authority}.{config_field}",
                    allow_empty=True,
                )

    return True


def load_taxonomy():
    if not TAXONOMY_FILE.is_file():
        raise FileNotFoundError(f"Taxonomy not found: {TAXONOMY_FILE}")

    try:
        data = json.loads(TAXONOMY_FILE.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid taxonomy JSON: {exc}") from exc

    validate_taxonomy(data)
    return data


def get_education_types():
    return load_taxonomy().get("education_types", {})


def get_authorities(education_type):
    education = get_education_types()
    if education_type not in education:
        raise ValueError(f"Unknown Education Type: {education_type}")
    return education[education_type]["authorities"]


def get_academic_options(education_type, authority):
    authorities = get_authorities(education_type)
    if authority not in authorities:
        raise ValueError(f"Unknown authority: {authority}")

    details = authorities[authority]
    hierarchy = get_education_types()[education_type]["hierarchy"]

    field_map = {
        "class": "classes",
        "subject": "subjects",
    }

    return {
        dimension: list(details[field_map.get(dimension, dimension)])
        for dimension in hierarchy
    }


# Legacy compatibility functions.
def get_boards():
    return list(load_taxonomy()["boards"])


def get_classes(board):
    data = load_taxonomy()["boards"].get(board)
    if data is None:
        raise ValueError(f"Unknown Board: {board}")
    return list(data["classes"])


def get_subjects(board):
    data = load_taxonomy()["boards"].get(board)
    if data is None:
        raise ValueError(f"Unknown Board: {board}")
    return list(data["subjects"])


def get_source_categories():
    return list(load_taxonomy()["source_categories"])
