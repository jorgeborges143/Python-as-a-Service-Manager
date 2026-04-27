"""Safe systemd/systemctl wrapper.

- NEVER uses shell=True.
- Only acts on services managed by this app (name-based allowlist check).
- Returns structured results.
"""

import os
import subprocess
from typing import List, Optional, Tuple

from flask import current_app


class SystemdError(Exception):
    pass


def _use_sudo() -> bool:
    """Return whether to prepend sudo, defaulting to True in app context."""
    try:
        return current_app.config.get("USE_SUDO", True)
    except RuntimeError:
        # Outside Flask app context (e.g., tests) — default to False
        return False


def _systemctl(*args: str, capture: bool = True) -> Tuple[bool, str, str, int]:
    """Run systemctl with safe argument list.

    Returns (success, stdout, stderr, returncode).
    """
    cmd = (["sudo"] if _use_sudo() else []) + ["systemctl"] + list(args)
    try:
        result = subprocess.run(
            cmd,
            capture_output=capture,
            text=True,
            check=False,
        )
        ok = result.returncode == 0
        return ok, result.stdout or "", result.stderr or "", result.returncode
    except FileNotFoundError:
        return False, "", "systemctl not found. Is this a systemd system?", 127
    except Exception as exc:
        return False, "", str(exc), 1


def is_systemd_available() -> bool:
    """Check if systemd is available on this host."""
    ok, _, _, _ = _systemctl("--version")
    return ok


def _managed_service_path(name: str) -> str:
    return os.path.join(current_app.config["SERVICE_FILES_DIR"], f"{name}.service")


def is_managed_service(name: str) -> bool:
    """Check if a service file exists in our managed directory."""
    return os.path.isfile(_managed_service_path(name))


def validate_managed(name: str) -> None:
    """Raise if the service is not managed by this app."""
    if not is_managed_service(name):
        raise SystemdError(f"Service '{name}' is not managed by this application.")


def daemon_reload() -> Tuple[bool, str]:
    ok, out, err, rc = _systemctl("daemon-reload")
    return ok, (out + err).strip() or "daemon-reload executed"


def _unit_name(name: str) -> str:
    """Ensure the unit name ends with .service."""
    return name if name.endswith(".service") else f"{name}.service"


def start(name: str) -> Tuple[bool, str]:
    validate_managed(name)
    ok, out, err, rc = _systemctl("start", _unit_name(name))
    return ok, (out + err).strip() or "start executed"


def stop(name: str) -> Tuple[bool, str]:
    validate_managed(name)
    ok, out, err, rc = _systemctl("stop", _unit_name(name))
    return ok, (out + err).strip() or "stop executed"


def restart(name: str) -> Tuple[bool, str]:
    validate_managed(name)
    ok, out, err, rc = _systemctl("restart", _unit_name(name))
    return ok, (out + err).strip() or "restart executed"


def enable(name: str) -> Tuple[bool, str]:
    validate_managed(name)
    ok, out, err, rc = _systemctl("enable", _unit_name(name))
    return ok, (out + err).strip() or "enable executed"


def disable(name: str) -> Tuple[bool, str]:
    validate_managed(name)
    ok, out, err, rc = _systemctl("disable", _unit_name(name))
    return ok, (out + err).strip() or "disable executed"


def status(name: str) -> Tuple[bool, str]:
    validate_managed(name)
    ok, out, err, rc = _systemctl("status", _unit_name(name))
    return ok, (out + err).strip()


def is_active(name: str) -> bool:
    validate_managed(name)
    ok, _, _, _ = _systemctl("is-active", _unit_name(name))
    return ok


def is_enabled(name: str) -> bool:
    validate_managed(name)
    ok, _, _, _ = _systemctl("is-enabled", _unit_name(name))
    return ok


def list_units() -> List[dict]:
    """Return list of systemd units with load/active/sub states."""
    ok, out, _, _ = _systemctl("list-units", "--type=service", "--no-pager", "--plain", "--no-legend")
    units = []
    if not ok:
        return units
    for line in out.splitlines():
        parts = line.strip().split(None, 4)
        if len(parts) >= 4:
            units.append(
                {
                    "unit": parts[0],
                    "load": parts[1],
                    "active": parts[2],
                    "sub": parts[3],
                    "description": parts[4] if len(parts) > 4 else "",
                }
            )
    return units


def verify_service_file(path: str) -> Tuple[bool, str]:
    """Run systemd-analyze verify on a service file if available.

    Returns (ok, message).
    """
    try:
        result = subprocess.run(
            ["systemd-analyze", "verify", path],
            capture_output=True,
            text=True,
            check=False,
        )
        # systemd-analyze verify returns 0 on success, non-zero with stderr on issues.
        if result.returncode == 0:
            return True, "Verification passed"
        return False, (result.stderr or result.stdout or "Verification failed").strip()
    except FileNotFoundError:
        return True, "systemd-analyze not available; skipping verification"
    except Exception as exc:
        return False, str(exc)


def write_service_file(name: str, content: str) -> Tuple[bool, str]:
    """Write a .service file to the managed directory.

    This function does NOT run as root; in production,
    the app should run under a user with passwordless sudo for
    a restricted set of commands, or the directory should be writable.
    """
    path = _managed_service_path(name)
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        return True, path
    except Exception as exc:
        return False, str(exc)


def remove_service_file(name: str) -> Tuple[bool, str]:
    """Remove a .service file from the managed directory."""
    path = _managed_service_path(name)
    if not os.path.isfile(path):
        return True, "File did not exist"
    try:
        os.remove(path)
        return True, path
    except Exception as exc:
        return False, str(exc)

