import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from starlette.datastructures import UploadFile

from src.ui.blic.services import upload_service


class TestUploadService(unittest.IsolatedAsyncioTestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.data_root = self.root / "data"
        self.destination = (
            self.data_root / "Board" / "icse" / "class10"
            / "physics" / "textbook" / "source"
        )
        self.destination.mkdir(parents=True)

        self.data_patch = patch.object(
            upload_service, "DATA_DIR", self.data_root
        )
        self.preview_patch = patch.object(
            upload_service,
            "preview_destination",
            return_value={
                "path": self.destination,
                "exists": True,
            },
        )
        self.create_patch = patch.object(
            upload_service, "create_destination"
        )
        self.scanner_patch = patch.object(
            upload_service, "scan_documents",
            side_effect=self.fake_scan,
        )

        self.data_patch.start()
        self.preview_patch.start()
        self.create_mock = self.create_patch.start()
        self.scanner_mock = self.scanner_patch.start()

    def tearDown(self):
        patch.stopall()
        self.temp_dir.cleanup()

    def fake_scan(self, data_folder, source_folder):
        records = []
        for index, file_path in enumerate(sorted(source_folder.glob("*.pdf")), 1):
            records.append({
                "document_id": f"DOC{index:06d}",
                "file": file_path.name,
                "path": str(file_path.relative_to(data_folder)).replace("\\", "/"),
                "status": "RAW",
            })
        return records

    def make_upload(self, filename, content=b"%PDF-test-content"):
        return UploadFile(
            filename=filename,
            file=io.BytesIO(content),
        )

    async def test_valid_single_pdf_upload(self):
        upload = self.make_upload("chapter.pdf")

        result = await upload_service.upload_pdfs(
            [upload], "icse", "class10", "physics", "textbook"
        )

        self.assertEqual(result["status"], "success")
        self.assertEqual(result["uploaded_count"], 1)
        self.assertEqual(result["documents"][0]["document_id"], "DOC000001")
        self.assertTrue((self.destination / "chapter.pdf").is_file())
        self.scanner_mock.assert_called_once()
        self.assertTrue(upload.file.closed)

    async def test_multiple_pdf_upload(self):
        uploads = [
            self.make_upload("chapter1.pdf"),
            self.make_upload("chapter2.pdf"),
        ]

        result = await upload_service.upload_pdfs(
            uploads, "icse", "class10", "physics", "textbook"
        )

        self.assertEqual(result["uploaded_count"], 2)
        self.assertEqual(
            {item["file"] for item in result["documents"]},
            {"chapter1.pdf", "chapter2.pdf"},
        )
        self.assertTrue((self.destination / "chapter1.pdf").is_file())
        self.assertTrue((self.destination / "chapter2.pdf").is_file())
        self.scanner_mock.assert_called_once()

    async def test_invalid_pdf_signature_rejected(self):
        upload = self.make_upload("invalid.pdf", b"NOT-A-PDF")

        with self.assertRaisesRegex(ValueError, "Invalid PDF signature"):
            await upload_service.upload_pdfs(
                [upload], "icse", "class10", "physics", "textbook"
            )

        self.assertFalse((self.destination / "invalid.pdf").exists())
        self.scanner_mock.assert_not_called()
        self.assertTrue(upload.file.closed)

    async def test_duplicate_filenames_rejected(self):
        uploads = [
            self.make_upload("duplicate.pdf"),
            self.make_upload("duplicate.pdf"),
        ]

        with self.assertRaisesRegex(ValueError, "Duplicate filenames"):
            await upload_service.upload_pdfs(
                uploads, "icse", "class10", "physics", "textbook"
            )

        self.assertEqual(list(self.destination.glob("*.pdf")), [])
        self.scanner_mock.assert_not_called()
        self.assertTrue(all(upload.file.closed for upload in uploads))

    async def test_existing_file_is_never_overwritten(self):
        existing = self.destination / "existing.pdf"
        existing.write_bytes(b"ORIGINAL-CONTENT")
        upload = self.make_upload("existing.pdf")

        with self.assertRaises(FileExistsError):
            await upload_service.upload_pdfs(
                [upload], "icse", "class10", "physics", "textbook"
            )

        self.assertEqual(existing.read_bytes(), b"ORIGINAL-CONTENT")
        self.scanner_mock.assert_not_called()

    async def test_scanner_failure_rolls_back_files_registry_and_metadata(self):
        registry = self.data_root / "document_registry.json"
        metadata = self.destination / "metadata.json"

        registry_before = b'{"original_registry": true}'
        metadata_before = b'{"original_metadata": true}'

        registry.write_bytes(registry_before)
        metadata.write_bytes(metadata_before)

        def failing_scan(data_folder, source_folder):
            registry.write_bytes(b'{"corrupted_registry": true}')
            metadata.write_bytes(b'{"corrupted_metadata": true}')
            raise RuntimeError("Simulated scanner failure")

        self.scanner_mock.side_effect = failing_scan
        upload = self.make_upload("rollback.pdf")

        with self.assertRaisesRegex(RuntimeError, "Simulated scanner failure"):
            await upload_service.upload_pdfs(
                [upload], "icse", "class10", "physics", "textbook"
            )

        self.assertFalse((self.destination / "rollback.pdf").exists())
        self.assertEqual(registry.read_bytes(), registry_before)
        self.assertEqual(metadata.read_bytes(), metadata_before)
        self.assertTrue(upload.file.closed)

    async def test_existing_destination_does_not_require_creation_confirmation(self):
        upload = self.make_upload("existing-folder.pdf")

        result = await upload_service.upload_pdfs(
            [upload], "icse", "class10", "physics", "textbook",
            confirm_folder_creation=False,
        )

        self.assertEqual(result["status"], "success")
        self.create_mock.assert_not_called()

    async def test_destination_outside_data_directory_is_rejected(self):
        outside = self.root / "outside"
        outside.mkdir()

        upload = self.make_upload("outside.pdf")

        with patch.object(
            upload_service,
            "preview_destination",
            return_value={"path": outside, "exists": True},
        ):
            with self.assertRaisesRegex(ValueError, "outside the project data directory"):
                await upload_service.upload_pdfs(
                    [upload], "icse", "class10", "physics", "textbook"
                )

        self.assertFalse((outside / "outside.pdf").exists())
        self.scanner_mock.assert_not_called()


if __name__ == "__main__":
    unittest.main()
