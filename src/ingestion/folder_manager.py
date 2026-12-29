"""Batman dynamic academic folder manager."""

from pathlib import Path

from src.ingestion.taxonomy_loader import (
    load_taxonomy,
    get_boards,
    get_classes,
    get_subjects,
    get_source_categories,
)


def _safe_path(root, parts):
    root = Path(root).resolve()
    target = root.joinpath(*parts).resolve()

    if not target.is_relative_to(root):
        raise ValueError("Target folder resolves outside the selected root.")

    return target


def _get_dynamic_target_path(
    root_dir, education_type, authority, academic_details, category
):
    taxonomy = load_taxonomy()

    education_types = taxonomy.get("education_types", {})

    if education_type not in education_types:
        raise ValueError(f"Unknown Education Type: {education_type}")

    education = education_types[education_type]
    authorities = education["authorities"]

    if authority not in authorities:
        raise ValueError(f"Unknown authority: {authority}")

    if category not in taxonomy["source_categories"]:
        raise ValueError(f"Invalid source category: {category}")

    if not isinstance(academic_details, dict):
        raise ValueError("Academic details must be an object.")

    hierarchy = education["hierarchy"]
    authority_data = authorities[authority]

    if set(academic_details) != set(hierarchy):
        raise ValueError("Academic selections do not match the configured hierarchy.")

    path_parts = [education_type, authority]

    field_map = {
        "class": "classes",
        "subject": "subjects",
    }

    for dimension in hierarchy:
        value = academic_details[dimension]
        config_field = field_map.get(dimension, dimension)
        allowed = authority_data[config_field]

        if value not in allowed:
            raise ValueError(
                f"Invalid {dimension} selection for {authority}: {value}"
            )

        path_parts.append(value)

    path_parts.extend([category, "source"])

    return _safe_path(root_dir, path_parts)


def preview_dynamic_target_folder(
    root_dir, education_type, authority, academic_details, category
):
    target = _get_dynamic_target_path(
        root_dir, education_type, authority, academic_details, category
    )

    return {"path": target, "exists": target.is_dir()}


def create_dynamic_target_folder(
    root_dir, education_type, authority, academic_details,
    category, confirm=False
):
    if confirm is not True:
        raise PermissionError(
            "Folder creation requires explicit confirmation."
        )

    target = _get_dynamic_target_path(
        root_dir, education_type, authority, academic_details, category
    )

    already_exists = target.is_dir()
    target.mkdir(parents=True, exist_ok=True)

    return {
        "path": target,
        "created": not already_exists,
    }


# Legacy School/Board compatibility.

def _get_expected_paths(root_dir):
    root = Path(root_dir).resolve()

    if not root.exists() or not root.is_dir():
        raise ValueError(f"Data root must be an existing directory: {root}")

    taxonomy = load_taxonomy()
    expected = []

    for board, details in taxonomy["boards"].items():
        for grade in details["classes"]:
            for subject in details["subjects"]:
                for category in taxonomy["source_categories"]:
                    expected.append(
                        _safe_path(
                            root,
                            [
                                "Board", board, grade, subject,
                                category, "source",
                            ],
                        )
                    )

    return root, expected


def _get_target_folder_path(root_dir, board, grade, subject, category):
    selections = {
        "board": (board, get_boards()),
        "class": (grade, get_classes(board)),
        "subject": (subject, get_subjects(board)),
        "category": (category, get_source_categories()),
    }

    for label, (value, allowed) in selections.items():
        if not isinstance(value, str) or value not in allowed:
            raise ValueError(f"Invalid {label} selection: {value!r}")

    return _safe_path(
        root_dir,
        ["Board", board, grade, subject, category, "source"],
    )


def preview_target_folder(root_dir, board, grade, subject, category):
    target = _get_target_folder_path(
        root_dir, board, grade, subject, category
    )
    return {"path": target, "exists": target.is_dir()}


def create_target_folder(
    root_dir, board, grade, subject, category, confirm=False
):
    if confirm is not True:
        raise PermissionError(
            "Folder creation requires explicit confirmation."
        )

    target = _get_target_folder_path(
        root_dir, board, grade, subject, category
    )

    already_exists = target.is_dir()
    target.mkdir(parents=True, exist_ok=True)

    return {"path": target, "created": not already_exists}


def preview_folders(root_dir):
    root, expected = _get_expected_paths(root_dir)
    existing = [path for path in expected if path.is_dir()]
    missing = [path for path in expected if not path.is_dir()]

    return {
        "root": root,
        "expected": len(expected),
        "existing": existing,
        "missing": missing,
    }


def create_folders(root_dir, confirm=False):
    if confirm is not True:
        raise PermissionError(
            "Folder creation requires explicit confirm=True."
        )

    report = preview_folders(root_dir)
    created = []

    for path in report["missing"]:
        path.mkdir(parents=True, exist_ok=True)
        created.append(path)

    return {
        "root": report["root"],
        "created": created,
        "already_existing": report["existing"],
        "created_count": len(created),
        "existing_count": len(report["existing"]),
    }
