import json
import tempfile
import unittest
from pathlib import Path

from src.ingestion.rapidocr_extractor import _load_valid_page


class RapidOCRCheckpointIntegrityTests(unittest.TestCase):

    def test_rejects_page_record_with_missing_image_sha256(self):
        with tempfile.TemporaryDirectory() as temp:
            checkpoint_dir = Path(temp)
            pages_dir = checkpoint_dir / "pages"
            records_dir = checkpoint_dir / "page_records"
            pages_dir.mkdir()
            records_dir.mkdir()

            image_path = pages_dir / "page_0001.png"
            image_path.write_bytes(b"synthetic-image-data")

            record = {
                "page": {
                    "page_number": 1,
                    "image": "pages/page_0001.png",
                    "text_blocks": [],
                },
                "markdown_lines": [],
            }

            record_path = records_dir / "page_0001.json"
            record_path.write_text(json.dumps(record), encoding="utf-8")

            result = _load_valid_page(checkpoint_dir, 1)

            self.assertIsNone(result)


    def test_rejects_checkpoint_when_source_content_changes(self):
        from src.ingestion.rapidocr_extractor import _load_or_create_checkpoint

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            pdf_path = root / "source.pdf"
            checkpoint_dir = root / "checkpoint"

            pdf_path.write_bytes(b"original-content")

            _load_or_create_checkpoint(
                checkpoint_dir, pdf_path, "DOC000001", 1.0, 2
            )

            pdf_path.write_bytes(b"modified-content")

            with self.assertRaisesRegex(ValueError, "source_sha256"):
                _load_or_create_checkpoint(
                    checkpoint_dir, pdf_path, "DOC000001", 1.0, 2
                )



    def test_rejects_checkpoint_with_out_of_range_completed_page(self):
        from src.ingestion.rapidocr_extractor import _load_or_create_checkpoint

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            pdf_path = root / "source.pdf"
            checkpoint_dir = root / "checkpoint"
            pdf_path.write_bytes(b"synthetic-pdf-content")

            _load_or_create_checkpoint(
                checkpoint_dir, pdf_path, "DOC000001", 1.0, 2
            )

            checkpoint_file = checkpoint_dir / "checkpoint.json"
            checkpoint = json.loads(checkpoint_file.read_text(encoding="utf-8"))
            checkpoint["completed_pages"] = [1, 3]
            checkpoint_file.write_text(json.dumps(checkpoint), encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "completed_pages"):
                _load_or_create_checkpoint(
                    checkpoint_dir, pdf_path, "DOC000001", 1.0, 2
                )


if __name__ == "__main__":
    unittest.main()
