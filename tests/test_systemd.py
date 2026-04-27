"""Tests for systemd wrappers with mocked subprocess."""

import unittest
from unittest.mock import patch, MagicMock

from app.systemd.service import (
    daemon_reload,
    start,
    stop,
    is_managed_service,
    verify_service_file,
    SystemdError,
)
from app.systemd.journal import get_logs


class MockResult:
    def __init__(self, returncode, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


class TestSystemdService(unittest.TestCase):

    @patch("app.systemd.service.subprocess.run")
    def test_daemon_reload(self, mock_run):
        mock_run.return_value = MockResult(0, "", "")
        ok, msg = daemon_reload()
        self.assertTrue(ok)
        mock_run.assert_called_once()
        args = mock_run.call_args[0][0]
        self.assertEqual(args[:2], ["systemctl", "daemon-reload"])

    @patch("app.systemd.service.subprocess.run")
    @patch("app.systemd.service.is_managed_service")
    def test_start_stop(self, mock_managed, mock_run):
        mock_managed.return_value = True
        mock_run.return_value = MockResult(0, "", "")
        ok, msg = start("myapp")
        self.assertTrue(ok)
        args = mock_run.call_args[0][0]
        self.assertEqual(args, ["systemctl", "start", "myapp.service"])

    @patch("app.systemd.service._managed_service_path")
    @patch("app.systemd.service.os.path.isfile")
    def test_is_managed_service(self, mock_isfile, mock_path):
        mock_path.return_value = "/fake/myapp.service"
        mock_isfile.return_value = True
        self.assertTrue(is_managed_service("myapp"))

    @patch("app.systemd.service.subprocess.run")
    def test_verify_service_file(self, mock_run):
        mock_run.return_value = MockResult(0, "", "")
        ok, msg = verify_service_file("/tmp/test.service")
        self.assertTrue(ok)
        args = mock_run.call_args[0][0]
        self.assertEqual(args[:2], ["systemd-analyze", "verify"])

    @patch("app.systemd.service.subprocess.run")
    def test_verify_not_found(self, mock_run):
        mock_run.side_effect = FileNotFoundError()
        ok, msg = verify_service_file("/tmp/test.service")
        self.assertTrue(ok)  # Graceful skip
        self.assertIn("not available", msg)


class TestJournalctl(unittest.TestCase):

    @patch("app.systemd.journal.subprocess.run")
    @patch("app.systemd.journal.validate_managed")
    def test_get_logs(self, mock_managed, mock_run):
        mock_managed.return_value = None
        mock_run.return_value = MockResult(0, "line1\nline2\n", "")
        ok, output = get_logs("myapp", lines=50)
        self.assertTrue(ok)
        self.assertIn("line1", output)
        args = mock_run.call_args[0][0]
        self.assertIn("-n", args)
        self.assertIn("50", args)


if __name__ == "__main__":
    unittest.main()

