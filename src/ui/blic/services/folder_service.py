"""BLIC folder service.

Provides controlled folder preview and creation operations.
Delegates all folder logic to the central ingestion folder manager.
"""

from src.config.paths import DATA_DIR
from src.ingestion.folder_manager import (
    preview_target_folder,
    create_target_folder,
)


def preview_destination(board, grade, subject, category):
    """Preview the selected source folder without creating it."""
    return preview_target_folder(
        DATA_DIR, board, grade, subject, category
    )


def create_destination(board, grade, subject, category, confirm=False):
    """Create the selected source folder after explicit confirmation."""
    return create_target_folder(
        DATA_DIR,
        board,
        grade,
        subject,
        category,
        confirm=confirm,
    )


# Configurable Education Type folder operations.
from src.ingestion.folder_manager import (
    preview_dynamic_target_folder,
    create_dynamic_target_folder,
)


def preview_dynamic_destination(education_type, authority, academic_details, category):
    return preview_dynamic_target_folder(
        DATA_DIR, education_type, authority, academic_details, category
    )


def create_dynamic_destination(
    education_type, authority, academic_details, category, confirm=False
):
    return create_dynamic_target_folder(
        DATA_DIR, education_type, authority, academic_details,
        category, confirm=confirm
    )
