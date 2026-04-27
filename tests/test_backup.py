"""Tests for backup manager."""

import os
import tempfile
import shutil
import unittest
from unittest.mock import patch

from app.backups.manager import (
    create_backup,
    restore_backup,
    delete_backup,
    list_backups,
    _safe_service_name,
)


class TestBackupManager(unittest.TestCase):

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmpdir)

    @patch("app.backups.manager._backup_dir")
    def test_create_and_list_backups(self, mock_dir):
        mock_dir.return_value = self.tmpdir
        service_path = os.path.join(self.tmpdir, "test.service")
        with open(service_path, "w") as f:
            f.write("[Service]\nExecStart=/bin/true\n")

        ok, fname = create_backup("test", service_path, "admin")
        self.assertTrue(ok)
        self.assertTrue(fname.startswith("test_"))
        self.assertTrue(fname.endswith(".service"))

        backups = list_backups("test")
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0]["filename"], fname)

    @patch("app.backups.manager._backup_dir")
    def test_restore_backup(self, mock_dir):
        mock_dir.return_value = self.tmpdir
        service_path = os.path.join(self.tmpdir, "test.service")
        with open(service_path, "w") as f:
            f.write("original")

        ok, fname = create_backup("test", service_path, "admin")
        self.assertTrue(ok)

        # Modify original
        with open(service_path, "w") as f:
            f.write("modified")

        ok2, msg = restore_backup("test", fname, "admin")
        self.assertTrue(ok2)

        with open(service_path) as f:
            content = f.read()
        self.assertEqual(content, "original")

    @patch("app.backups.manager._backup_dir")
    def test_delete_backup(self, mock_dir):
        mock_dir.return_value = self.tmpdir
        service_path = os.path.join(self.tmpdir, "test.service")
        with open(service_path, "w") as f:
            f.write("data")

        ok, fname = create_backup("test", service_path, "admin")
        self.assertTrue(ok)

        ok2, msg = delete_backup("test", fname, "admin")
        self.assertTrue(ok2)
        self.assertEqual(len(list_backups("test")), 0)

    def test_safe_service_name(self):
        self.assertEqual(_safe_service_name("my-app"), "my-app")
        self.assertEqual(_safe_service_name("../../etc"), "__etc")


if __name__ == "__main__":
    unittest.main()

