import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.ingestion import document_scanner as scanner


TEST_TAXONOMY = {
    "schema_version": 1,
    "boards": {
        "icse": {
            "classes": ["class10"],
            "subjects": ["physics", "chemistry", "biology", "maths"],
        }
    },
    "source_categories": [
        "textbook",
        "notes",
        "pyq",
        "question_bank",
        "references",
        "samplesolvedpapers",
    ],
}


class DocumentScannerTests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

        self.source = (
            self.root
            / "Board"
            / "icse"
            / "class10"
            / "physics"
            / "textbook"
            / "source"
        )
        self.source.mkdir(parents=True)

        self.taxonomy_patch = patch.object(
            scanner,
            "load_taxonomy",
            return_value=TEST_TAXONOMY,
        )
        self.taxonomy_patch.start()

    def tearDown(self):
        self.taxonomy_patch.stop()
        self.temp_dir.cleanup()

    def create_pdf(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"%PDF-test")
        return path

    def run_scan(self):
        return scanner.scan_documents(self.root)

    def test_registers_valid_pdf(self):
        self.create_pdf(self.source / "physics.pdf")

        registry = self.run_scan()

        self.assertEqual(len(registry), 1)
        self.assertEqual(registry[0]["document_id"], "DOC000001")
        self.assertEqual(registry[0]["board"], "ICSE")
        self.assertEqual(registry[0]["grade"], "10")
        self.assertEqual(registry[0]["subject"], "Physics")
        self.assertEqual(registry[0]["source_type"], "textbook")
        self.assertEqual(registry[0]["status"], "RAW")

    def test_discovers_nested_pdfs_recursively(self):
        self.create_pdf(self.source / "chapter1" / "lesson.pdf")
        self.create_pdf(self.source / "chapter2" / "lesson.pdf")

        registry = self.run_scan()

        self.assertEqual(len(registry), 2)
        self.assertEqual(
            {Path(record["path"]).name for record in registry},
            {"lesson.pdf"},
        )

    def test_skips_invalid_taxonomy_paths(self):
        invalid_sources = [
            self.root / "Board/cbse/class10/physics/textbook/source",
            self.root / "Board/icse/class12/physics/textbook/source",
            self.root / "Board/icse/class10/history/textbook/source",
            self.root / "Board/icse/class10/physics/unknown/source",
        ]

        for source in invalid_sources:
            self.create_pdf(source / "invalid.pdf")

        registry = self.run_scan()

        self.assertEqual(registry, [])

        for source in invalid_sources:
            self.assertFalse((source / "metadata.json").exists())

    def test_excludes_all_operational_directories(self):
        excluded_names = [
            "staging",
            "archive",
            "generated",
            "reports",
            "output",
            "__pycache__",
        ]

        self.create_pdf(self.source / "valid.pdf")

        for name in excluded_names:
            self.create_pdf(
                self.source / "nested" / name / f"{name}.pdf"
            )

        registry = self.run_scan()

        self.assertEqual(len(registry), 1)
        self.assertEqual(registry[0]["file"], "valid.pdf")

    def test_preserves_existing_registry_record(self):
        pdf = self.create_pdf(self.source / "existing.pdf")
        relative_path = str(pdf.relative_to(self.root)).replace("\\", "/")

        original_record = {
            "document_id": "DOC000025",
            "file": "existing.pdf",
            "path": relative_path,
            "board": "ICSE",
            "grade": "10",
            "subject": "Physics",
            "source_type": "textbook",
            "status": "INDEXED",
            "processing": {
                "engine": "rapidocr",
                "status": "completed",
                "artifact_folder": "rapidocr_pilot",
            },
            "custom_field": "preserve-me",
        }

        registry_file = self.root / "document_registry.json"
        registry_file.write_text(
            json.dumps([original_record], indent=4),
            encoding="utf-8",
        )

        registry = self.run_scan()

        self.assertEqual(len(registry), 1)
        self.assertEqual(registry[0], original_record)

        folder_metadata = json.loads(
            (self.source / "metadata.json").read_text(encoding="utf-8")
        )
        self.assertEqual(folder_metadata, [original_record])

    def test_assigns_next_document_id(self):
        self.create_pdf(self.source / "new.pdf")

        registry_file = self.root / "document_registry.json"
        registry_file.write_text(
            json.dumps([
                {
                    "document_id": "DOC000042",
                    "file": "old.pdf",
                    "path": "old/path.pdf",
                    "board": "ICSE",
                    "grade": "10",
                    "subject": "Physics",
                    "source_type": "textbook",
                    "status": "RAW",
                }
            ]),
            encoding="utf-8",
        )

        registry = self.run_scan()

        new_record = next(
            record for record in registry
            if record["file"] == "new.pdf"
        )
        self.assertEqual(new_record["document_id"], "DOC000043")

    def test_repeat_scan_is_idempotent(self):
        self.create_pdf(self.source / "repeat.pdf")

        first_registry = self.run_scan()
        second_registry = self.run_scan()

        self.assertEqual(first_registry, second_registry)
        self.assertEqual(len(second_registry), 1)

    def test_ignores_pdfs_outside_source(self):
        self.create_pdf(self.root / "Board/icse/class10/physics/textbook/outside.pdf")
        self.create_pdf(self.source / "inside.pdf")

        registry = self.run_scan()

        self.assertEqual(len(registry), 1)
        self.assertEqual(registry[0]["file"], "inside.pdf")


if __name__ == "__main__":
    unittest.main()
