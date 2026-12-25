"""BLIC taxonomy service.

Reuses the central taxonomy loader without duplicating configuration.
"""

from src.ingestion.taxonomy_loader import (
    get_boards,
    get_classes,
    get_subjects,
    get_source_categories,
)


def get_taxonomy_options():
    """Return all available taxonomy options for the BLIC interface."""
    boards = get_boards()

    return {
        "boards": boards,
        "classes": {
            board: get_classes(board)
            for board in boards
        },
        "subjects": {
            board: get_subjects(board)
            for board in boards
        },
        "source_categories": get_source_categories(),
    }
