"""Tests for input validation."""

import unittest
from app.services.validator import (
    normalize_service_name,
    validate_path,
    validate_environment_variable_name,
    validate_environment_variables,
    validate_directive_safety,
    ValidationError,
)


class TestValidator(unittest.TestCase):

    def test_valid_service_names(self):
        self.assertEqual(normalize_service_name("my-app"), "my-app")
        self.assertEqual(normalize_service_name("my_app"), "my_app")
        self.assertEqual(normalize_service_name("my.app"), "my.app")
        self.assertEqual(normalize_service_name("MyApp123"), "MyApp123")

    def test_invalid_service_names(self):
        with self.assertRaises(ValidationError):
            normalize_service_name("")
        with self.assertRaises(ValidationError):
            normalize_service_name("my app")
        with self.assertRaises(ValidationError):
            normalize_service_name("../etc")
        with self.assertRaises(ValidationError):
            normalize_service_name("-badstart")
        with self.assertRaises(ValidationError):
            normalize_service_name("bad..name")

    def test_path_traversal(self):
        with self.assertRaises(ValidationError):
            validate_path("Working directory", "/opt/../etc/passwd")
        with self.assertRaises(ValidationError):
            validate_path("Script", "/opt/app\x00.py")

    def test_env_var_names(self):
        self.assertEqual(validate_environment_variable_name("FOO"), "FOO")
        self.assertEqual(validate_environment_variable_name("_BAR"), "_BAR")
        self.assertEqual(validate_environment_variable_name("BAZ2"), "BAZ2")
        with self.assertRaises(ValidationError):
            validate_environment_variable_name("2BAD")
        with self.assertRaises(ValidationError):
            validate_environment_variable_name("BAD-NAME")

    def test_env_vars_pairs(self):
        result = validate_environment_variables([("A", "1"), ("B", "2")])
        self.assertEqual(result, {"A": "1", "B": "2"})

    def test_duplicate_env_vars(self):
        with self.assertRaises(ValidationError):
            validate_environment_variables([("A", "1"), ("A", "2")])

    def test_dangerous_directives(self):
        with self.assertRaises(ValidationError):
            validate_directive_safety("ExecStartPre=/bin/rm -rf /")
        with self.assertRaises(ValidationError):
            validate_directive_safety("SystemCallFilter=@reboot")

    def test_safe_directives(self):
        # Should not raise
        validate_directive_safety("Description=My app")
        validate_directive_safety("User=appuser")


if __name__ == "__main__":
    unittest.main()

