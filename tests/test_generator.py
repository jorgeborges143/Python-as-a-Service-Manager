"""Tests for systemd service file generator."""

import unittest
from app.models import Service
from app.services.generator import generate_service_file, generate_exec_start


class TestGenerator(unittest.TestCase):

    def test_basic_generation(self):
        svc = Service(
            name="test-app",
            description="Test application",
            working_directory="/opt/test",
            script_path="/opt/test/main.py",
            python_executable="/usr/bin/python3",
            exec_start="/usr/bin/python3 /opt/test/main.py",
            run_user="testuser",
            run_group="testgroup",
            restart_policy="always",
            restart_sec=10,
            service_type="simple",
            standard_output="journal",
            standard_error="journal",
            wanted_by="multi-user.target",
        )
        content = generate_service_file(svc)
        self.assertIn("[Unit]", content)
        self.assertIn("Description=Test application", content)
        self.assertIn("[Service]", content)
        self.assertIn("ExecStart=/usr/bin/python3 /opt/test/main.py", content)
        self.assertIn("User=testuser", content)
        self.assertIn("Group=testgroup", content)
        self.assertIn("Restart=always", content)
        self.assertIn("RestartSec=10", content)
        self.assertIn("[Install]", content)
        self.assertIn("WantedBy=multi-user.target", content)

    def test_env_vars_generation(self):
        import json
        svc = Service(
            name="env-app",
            working_directory="/opt/env",
            script_path="/opt/env/app.py",
            python_executable="/usr/bin/python3",
            exec_start="/usr/bin/python3 /opt/env/app.py",
            environment_variables=json.dumps({"FOO": "bar", "BAZ": "qux"}),
            run_user="root",
            restart_policy="on-failure",
            service_type="simple",
            standard_output="journal",
            standard_error="journal",
            wanted_by="multi-user.target",
        )
        content = generate_service_file(svc)
        self.assertIn("Environment=FOO=bar BAZ=qux", content)

    def test_security_options(self):
        svc = Service(
            name="secure-app",
            working_directory="/opt/secure",
            script_path="/opt/secure/app.py",
            python_executable="/usr/bin/python3",
            exec_start="/usr/bin/python3 /opt/secure/app.py",
            run_user="nobody",
            restart_policy="no",
            service_type="simple",
            no_new_privileges=True,
            private_tmp=True,
            protect_system="strict",
            protect_home="yes",
            standard_output="journal",
            standard_error="journal",
            wanted_by="multi-user.target",
        )
        content = generate_service_file(svc)
        self.assertIn("NoNewPrivileges=true", content)
        self.assertIn("PrivateTmp=true", content)
        self.assertIn("ProtectSystem=strict", content)
        self.assertIn("ProtectHome=yes", content)

    def test_exec_start_builder(self):
        out = generate_exec_start("/venv/bin/python", "/app/main.py", '["--host", "0.0.0.0"]')
        self.assertEqual(out, '/venv/bin/python /app/main.py --host 0.0.0.0')

    def test_exec_start_no_args(self):
        out = generate_exec_start("/usr/bin/python3", "/app/main.py", "")
        self.assertEqual(out, "/usr/bin/python3 /app/main.py")


if __name__ == "__main__":
    unittest.main()

