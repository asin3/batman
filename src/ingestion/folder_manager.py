"""
Batman Student

Module:
folder_manager.py

Purpose:
Manage canonical source folders using the approved taxonomy.

Safety:
- Requires an explicit data root.
- Preview is the default operation.
- Creation requires explicit confirmation.
- Never moves, renames or deletes existing files.
"""

from pathlib import Path

from src.ingestion.taxonomy_loader import load_taxonomy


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
                    path = (
                        root / "Board" / board / grade
                        / subject / category / "source"
                    ).resolve()

                    if not path.is_relative_to(root):
                        raise ValueError(f"Unsafe folder path: {path}")

                    expected.append(path)

    return root, expected



def _get_target_folder_path(root_dir, board, grade, subject, category):
    from src.ingestion.taxonomy_loader import (
        get_boards,
        get_classes,
        get_subjects,
        get_source_categories,
    )

    root = Path(root_dir).resolve()

    if not root.exists() or not root.is_dir():
        raise ValueError(f"Invalid root directory: {root}")

    selections = {
        "board": (board, get_boards()),
        "class": (grade, get_classes(board)),
        "subject": (subject, get_subjects(board)),
        "category": (category, get_source_categories()),
    }

    for label, (value, allowed_values) in selections.items():
        if not isinstance(value, str) or value not in allowed_values:
            raise ValueError(f"Invalid {label} selection: {value!r}")

    target = (
        root / "Board" / board / grade / subject / category / "source"
    ).resolve()

    try:
        target.relative_to(root)
    except ValueError:
        raise ValueError("Target folder resolves outside the selected root.")

    return target


def preview_target_folder(root_dir, board, grade, subject, category):
    """Preview one taxonomy-selected source folder without creating it."""
    target = _get_target_folder_path(
        root_dir, board, grade, subject, category
    )

    return {
        "path": target,
        "exists": target.is_dir(),
    }


def create_target_folder(
    root_dir, board, grade, subject, category, confirm=False
):
    """Create only the selected source folder after explicit confirmation."""
    if confirm is not True:
        raise PermissionError(
            "Folder creation requires explicit confirmation."
        )

    target = _get_target_folder_path(
        root_dir, board, grade, subject, category
    )

    already_exists = target.is_dir()
    target.mkdir(parents=True, exist_ok=True)

    return {
        "path": target,
        "created": not already_exists,
    }


def preview_folders(root_dir):
    """Report existing and missing source folders without changes."""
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
    """Create missing source folders only after explicit confirmation."""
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
