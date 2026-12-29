"""BLIC upload service.

Validates and saves PDF uploads, then registers them through the
existing targeted document scanner.

Does not execute OCR or downstream ingestion.
"""

from collections import Counter
from pathlib import Path

from fastapi import UploadFile

from src.config.paths import DATA_DIR
from src.ingestion.document_scanner import scan_documents
from src.ingestion.folder_manager import create_dynamic_target_folder
from src.ui.blic.services.folder_service import create_destination


MAX_PDF_SIZE = 100 * 1024 * 1024
PDF_SIGNATURE = b"%PDF-"


def _validate_uploads(uploads):
    """Validate the complete upload batch before writing any files."""
    if not uploads:
        raise ValueError("At least one PDF must be uploaded.")

    filenames = []

    for upload in uploads:
        filename = upload.filename

        if (
            not filename
            or Path(filename).name != filename
            or "/" in filename
            or "\\" in filename
        ):
            raise ValueError(f"Invalid filename: {filename!r}")

        if Path(filename).suffix.lower() != ".pdf":
            raise ValueError(f"Only PDF files are accepted: {filename}")

        filenames.append(filename)

    duplicates = [
        name for name, count in Counter(filenames).items() if count > 1
    ]

    if duplicates:
        raise ValueError(
            f"Duplicate filenames in upload batch: {duplicates}"
        )

    return filenames


async def _read_and_validate_content(uploads, filenames):
    """Read and validate all PDF contents before saving any file."""
    validated = []

    for upload, filename in zip(uploads, filenames):
        content = await upload.read(MAX_PDF_SIZE + 1)

        if len(content) > MAX_PDF_SIZE:
            raise ValueError(
                f"PDF exceeds the 100 MB limit: {filename}"
            )

        if not content.startswith(PDF_SIGNATURE):
            raise ValueError(f"Invalid PDF signature: {filename}")

        validated.append((filename, content))

    return validated


async def upload_pdfs(
    uploads,
    board,
    grade,
    subject,
    category,
):
    """Save PDFs and register them in the selected taxonomy source."""

    try:
        filenames = _validate_uploads(uploads)
        validated_files = await _read_and_validate_content(
            uploads, filenames
        )

        destination = create_destination(
            board,
            grade,
            subject,
            category,
            confirm=True,
        )
        destination_path = Path(destination["path"]).resolve()

        data_root = DATA_DIR.resolve()

        try:
            destination_path.relative_to(data_root)
        except ValueError:
            raise ValueError(
                "Upload destination is outside the project data directory."
            )

        if not destination_path.is_dir():
            raise ValueError("Destination folder does not exist.")

        for filename, _ in validated_files:
            target = destination_path / filename

            if target.exists():
                raise FileExistsError(
                    f"File already exists; overwrite prohibited: {filename}"
                )

        registry_file = data_root / "document_registry.json"
        metadata_file = destination_path / "metadata.json"

        registry_before = (
            registry_file.read_bytes() if registry_file.exists() else None
        )
        metadata_before = (
            metadata_file.read_bytes() if metadata_file.exists() else None
        )

        saved_files = []

        try:
            for filename, content in validated_files:
                target = destination_path / filename

                with target.open("xb") as file:
                    saved_files.append(target)
                    file.write(content)

            registry = scan_documents(
                data_folder=data_root,
                source_folder=destination_path,
            )

            uploaded_relative_paths = {
                str(file.relative_to(data_root)).replace("\\", "/")
                for file in saved_files
            }

            registered = [
                record
                for record in registry
                if record["path"] in uploaded_relative_paths
            ]

            if len(registered) != len(saved_files):
                raise RuntimeError(
                    "Scanner did not register every uploaded PDF."
                )

            return {
                "status": "success",
                "uploaded_count": len(saved_files),
                "documents": [
                    {
                        "document_id": record["document_id"],
                        "file": record["file"],
                        "status": record["status"],
                    }
                    for record in registered
                ],
            }

        except Exception:
            for file in saved_files:
                if file.exists():
                    file.unlink()

            if registry_before is None:
                registry_file.unlink(missing_ok=True)
            else:
                registry_file.write_bytes(registry_before)

            if metadata_before is None:
                metadata_file.unlink(missing_ok=True)
            else:
                metadata_file.write_bytes(metadata_before)

            raise

    finally:
        for upload in uploads:
            await upload.close()


async def upload_pdfs_dynamic(
    uploads, education_type, authority, academic_details, category,
    data_root=None
):
    """Save and register PDFs using configurable academic identity."""
    saved_files = []
    data_root = Path(data_root or DATA_DIR).resolve()
    registry_file = data_root / "document_registry.json"
    metadata_file = None
    registry_before = None
    metadata_before = None

    try:
        filenames = _validate_uploads(uploads)
        validated_files = await _read_and_validate_content(uploads, filenames)

        destination_path = create_dynamic_target_folder(
            data_root,
            education_type,
            authority,
            academic_details,
            category,
            confirm=True,
        )
        destination_path = Path(destination_path["path"]).resolve()

        try:
            destination_path.relative_to(data_root)
        except ValueError:
            raise ValueError(
                "Upload destination is outside the project data directory."
            )

        if not destination_path.is_dir():
            raise ValueError("Destination folder does not exist.")

        for filename, _ in validated_files:
            target = destination_path / filename
            if target.exists():
                raise FileExistsError(
                    f"File already exists; overwrite prohibited: {filename}"
                )

        metadata_file = destination_path / "metadata.json"
        registry_before = (
            registry_file.read_bytes() if registry_file.exists() else None
        )
        metadata_before = (
            metadata_file.read_bytes() if metadata_file.exists() else None
        )

        for filename, content in validated_files:
            target = destination_path / filename
            with target.open("xb") as file:
                saved_files.append(target)
                file.write(content)

        registry = scan_documents(
            data_folder=data_root,
            source_folder=destination_path,
        )

        uploaded_paths = {
            str(file.relative_to(data_root)).replace("\\", "/")
            for file in saved_files
        }
        registered = [
            record for record in registry
            if record["path"] in uploaded_paths
        ]

        if len(registered) != len(saved_files):
            raise RuntimeError(
                "Scanner did not register every uploaded PDF."
            )

        return {
            "status": "success",
            "uploaded_count": len(saved_files),
            "documents": [
                {
                    "document_id": record["document_id"],
                    "file": record["file"],
                    "status": record["status"],
                    "education_type": record.get("education_type"),
                    "authority": record.get("authority"),
                    "academic_details": record.get("academic_details"),
                }
                for record in registered
            ],
        }

    except Exception:
        for file in saved_files:
            if file.exists():
                file.unlink()

        if registry_before is None:
            registry_file.unlink(missing_ok=True)
        else:
            registry_file.write_bytes(registry_before)

        if metadata_file is not None:
            if metadata_before is None:
                metadata_file.unlink(missing_ok=True)
            else:
                metadata_file.write_bytes(metadata_before)

        raise

    finally:
        for upload in uploads:
            await upload.close()
