import tempfile
import unittest
from pathlib import Path

from src.ingestion.folder_manager import (
    create_folders,
    preview_folders,
)


class TestFolderManager(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_expected_folder_count(self):
        report = preview_folders(self.root)
        self.assertEqual(report["expected"], 24)

    def test_preview_does_not_create_folders(self):
        report = preview_folders(self.root)
        self.assertEqual(len(report["missing"]), 24)
        self.assertFalse((self.root / "Board").exists())

    def test_creation_requires_confirmation(self):
        with self.assertRaises(PermissionError):
            create_folders(self.root)

    def test_confirmed_creation(self):
        result = create_folders(self.root, confirm=True)
        self.assertEqual(result["created_count"], 24)
        self.assertEqual(len(preview_folders(self.root)["missing"]), 0)

    def test_repeated_creation_is_idempotent(self):
        create_folders(self.root, confirm=True)
        result = create_folders(self.root, confirm=True)
        self.assertEqual(result["created_count"], 0)
        self.assertEqual(result["existing_count"], 24)

    def test_invalid_root_is_rejected(self):
        invalid_root = self.root / "does_not_exist"
        with self.assertRaises(ValueError):
            preview_folders(invalid_root)


if __name__ == "__main__":
    unittest.main()
