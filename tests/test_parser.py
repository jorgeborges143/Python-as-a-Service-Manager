"""Tests for .service file parser."""

import os
import tempfile
import unittest

from app.services.parser import parse_service_file


class TestParser(unittest.TestCase):

    def _write(self, content):
        fd, path = tempfile.mkstemp(suffix=".service")
        os.write(fd, content.encode())
        os.close(fd)
        self.addCleanup(os.remove, path)
        return path

    def test_parse_basic(self):
        content = """[Unit]
Description=My App
After=network.target

[Service]
Type=simple
User=appuser
Group=appgroup
WorkingDirectory=/opt/app
ExecStart=/venv/bin/python /opt/app/main.py --port 8080
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
"""
        path = self._write(content)
        result, error = parse_service_file(path)
        self.assertEqual(error, "")
        self.assertEqual(result.data.get("description"), "My App")
        self.assertEqual(result.data.get("run_user"), "appuser")
        self.assertEqual(result.data.get("run_group"), "appgroup")
        self.assertEqual(result.data.get("working_directory"), "/opt/app")
        self.assertEqual(result.data.get("restart_policy"), "always")
        self.assertEqual(result.data.get("restart_sec"), 10)
        self.assertEqual(result.data.get("python_executable"), "/venv/bin/python")
        self.assertEqual(result.data.get("script_path"), "/opt/app/main.py")

    def test_parse_env(self):
        content = """[Service]
ExecStart=/usr/bin/python3 /app/run.py
Environment=FOO=bar BAZ=qux
"""
        path = self._write(content)
        result, error = parse_service_file(path)
        self.assertEqual(error, "")
        import json
        env = json.loads(result.data.get("environment_variables", "{}"))
        self.assertEqual(env.get("FOO"), "bar")
        self.assertEqual(env.get("BAZ"), "qux")

    def test_unsupported_directives(self):
        content = """[Service]
ExecStart=/bin/true
Nice=10
"""
        path = self._write(content)
        result, error = parse_service_file(path)
        self.assertEqual(error, "")
        self.assertTrue(any("Nice=10" in line for line in result.unsupported))

    def test_dangerous_directive_blocked(self):
        content = """[Service]
ExecStartPre=/bin/rm -rf /
"""
        path = self._write(content)
        result, error = parse_service_file(path)
        self.assertNotEqual(error, "")
        self.assertIn("Dangerous", error)


if __name__ == "__main__":
    unittest.main()

