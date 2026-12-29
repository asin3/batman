"""BLIC taxonomy service — Education Type and legacy options."""
from src.ingestion.taxonomy_loader import (
    get_education_types,
    get_boards,
    get_classes,
    get_subjects,
    get_source_categories,
)

def get_taxonomy_options():
    boards = get_boards()
    return {
        "education_types": get_education_types(),
        "boards": boards,
        "classes": {board: get_classes(board) for board in boards},
        "subjects": {board: get_subjects(board) for board in boards},
        "source_categories": get_source_categories(),
    }
