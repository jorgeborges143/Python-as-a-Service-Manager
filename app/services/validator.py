"""Input validation and safety checks.

- Service name normalization
- Path traversal protection
- Dangerous systemd directive detection
- Environment variable name validation
"""

import os
import re
from pathlib import Path
from typing import List, Optional, Tuple

from flask import current_app


class ValidationError(Exception):
    pass


# Safe service name pattern: alphanumerics, hyphens, underscores, dots
SERVICE_NAME_RE = re.compile(r"^[A-Za-z0-9._-]+$")

# Dangerous directives that we refuse to generate/allow
DANGEROUS_DIRECTIVES = {
    "ExecStartPre",
    "ExecStartPost",
    "ExecStop",
    "ExecStopPost",
    "ExecReload",
    "ExecCondition",
    "PassEnvironment",
    "LoadCredential",
    "SetCredential",
    "ImportCredential",
    "AmbientCapabilities",
    "CapabilityBoundingSet",  # allowed in form, but raw injection blocked
    "SystemCallFilter",
    "SystemCallArchitectures",
    "RestrictNamespaces",
    "MountFlags",
    "RootDirectory",
    "RootImage",
}

# Allowed KillMode values
ALLOWED_KILL_MODES = {"control-group", "process", "mixed", "none"}
ALLOWED_KILL_SIGNALS = {"SIGTERM", "SIGKILL", "SIGHUP", "SIGINT", "SIGUSR1", "SIGUSR2"}
ALLOWED_RESTART_POLICIES = {"no", "on-success", "on-failure", "on-abnormal", "on-watchdog", "on-abort", "always"}
ALLOWED_SERVICE_TYPES = {"simple", "forking", "oneshot", "dbus", "notify", "idle"}
ALLOWED_PROTECT_VALUES = {"yes", "no", "read-only", "strict"}


def normalize_service_name(name: str) -> str:
    """Normalize and validate a service name.

    Returns the normalized name or raises ValidationError.
    """
    name = name.strip()
    if not name:
        raise ValidationError("Service name is required.")
    if len(name) > 128:
        raise ValidationError("Service name must be 128 characters or fewer.")
    if not SERVICE_NAME_RE.match(name):
        raise ValidationError(
            "Service name may only contain letters, numbers, hyphens, underscores, and dots."
        )
    if name.startswith("-") or name.startswith("."):
        raise ValidationError("Service name must not start with a hyphen or dot.")
    if ".." in name:
        raise ValidationError("Service name must not contain consecutive dots.")
    return name


def _is_path_safe(value: str) -> bool:
    """Check for path traversal attempts."""
    if not value:
        return True
    if ".." in value:
        return False
    # Reject null bytes
    if "\x00" in value:
        return False
    return True


def validate_path(field_name: str, value: str, must_exist: bool = False) -> str:
    """Validate a filesystem path.

    Returns the cleaned path or raises ValidationError.
    """
    value = value.strip()
    if not value:
        raise ValidationError(f"{field_name} is required.")
    if not _is_path_safe(value):
        raise ValidationError(f"{field_name} contains unsafe path characters.")
    if must_exist and not os.path.exists(value):
        raise ValidationError(f"{field_name} does not exist: {value}")
    return value


def validate_executable_path(value: str, must_exist: bool = True) -> str:
    """Validate a Python executable path."""
    return validate_path("Python executable", value, must_exist=must_exist)


def validate_venv(value: Optional[str], must_exist: bool = True) -> Optional[str]:
    """Validate a virtualenv path."""
    if not value:
        return None
    value = value.strip()
    if not _is_path_safe(value):
        raise ValidationError("Virtualenv path contains unsafe characters.")
    if must_exist:
        if not os.path.isdir(value):
            raise ValidationError(f"Virtualenv directory does not exist: {value}")
        python_inside = os.path.join(value, "bin", "python")
        if not os.path.isfile(python_inside):
            raise ValidationError(f"No Python executable found inside venv: {python_inside}")
    return value


def validate_environment_variable_name(name: str) -> str:
    """Validate an environment variable name (shell-safe)."""
    name = name.strip()
    if not name:
        raise ValidationError("Environment variable name cannot be empty.")
    if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", name):
        raise ValidationError(
            f"Invalid environment variable name: {name}. Must match [A-Za-z_][A-Za-z0-9_]*"
        )
    if name in {"PATH", "LD_PRELOAD", "LD_LIBRARY_PATH"}:
        # Allow but warn; we don't block here, just sanitize later if needed
        pass
    return name


def validate_environment_variables(pairs: List[Tuple[str, str]]) -> dict:
    """Validate a list of (key, value) env vars and return a dict.

    Raises ValidationError on issues.
    """
    result = {}
    seen = set()
    for key, value in pairs:
        key = key.strip()
        value = value.strip()
        if not key:
            continue
        validate_environment_variable_name(key)
        if key in seen:
            raise ValidationError(f"Duplicate environment variable: {key}")
        seen.add(key)
        result[key] = value
    return result


def validate_directive_safety(raw_text: str) -> None:
    """Scan raw text for dangerous directives (import/preview safety).

    Raises ValidationError if dangerous directives are found.
    """
    for line in raw_text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#") or not stripped:
            continue
        directive = stripped.split("=")[0].strip()
        # Normalize directive name (remove potential +/- prefixes)
        clean = directive.lstrip("+-!")
        if clean in DANGEROUS_DIRECTIVES:
            raise ValidationError(
                f"Dangerous or unsupported directive detected: {directive}"
            )


def validate_service_name_unique(name: str, exclude_id: Optional[int] = None) -> None:
    """Ensure a service name is unique in the database."""
    from app.models import Service

    query = Service.query.filter_by(name=name)
    if exclude_id:
        query = query.filter(Service.id != exclude_id)
    if query.first():
        raise ValidationError(f"A service named '{name}' already exists.")


def validate_group(value: Optional[str]) -> Optional[str]:
    """Validate a Linux group name."""
    if not value:
        return None
    value = value.strip()
    if not re.match(r"^[a-zA-Z0-9_-]+$", value):
        raise ValidationError("Group name contains invalid characters.")
    return value


def validate_user(value: str) -> str:
    """Validate a Linux user name."""
    value = value.strip()
    if not value:
        raise ValidationError("User is required.")
    if not re.match(r"^[a-zA-Z0-9_-]+$", value):
        raise ValidationError("User name contains invalid characters.")
    return value


def validate_select_value(field: str, value: str, allowed: set) -> str:
    if value not in allowed:
        raise ValidationError(f"Invalid value for {field}: {value}")
    return value

