"""Safe journalctl wrapper for reading service logs.

- NEVER uses shell=True.
- Only reads managed services.
"""

import subprocess
from typing import Tuple

from flask import current_app

from app.systemd.service import validate_managed


class JournalError(Exception):
    pass


def _use_sudo() -> bool:
    """Return whether to prepend sudo, defaulting to True in app context."""
    try:
        return current_app.config.get("USE_SUDO", True)
    except RuntimeError:
        # Outside Flask app context (e.g., tests) — default to False
        return False


def _journalctl(*args: str) -> Tuple[bool, str, str, int]:
    """Run journalctl with safe argument list.

    Returns (success, stdout, stderr, returncode).
    """
    cmd = (["sudo"] if _use_sudo() else []) + ["journalctl"] + list(args)
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=False,
        )
        ok = result.returncode == 0
        return ok, result.stdout or "", result.stderr or "", result.returncode
    except FileNotFoundError:
        return False, "", "journalctl not found", 127
    except Exception as exc:
        return False, "", str(exc), 1


def get_logs(
    service_name: str,
    lines: int = 100,
    since: str = "",
    until: str = "",
    priority: str = "",
    follow: bool = False,
) -> Tuple[bool, str]:
    """Retrieve logs for a managed service.

    Args:
        service_name: The systemd unit name.
        lines: Number of recent lines (0 for all).
        since: systemd time spec, e.g. '1 hour ago'.
        until: systemd time spec.
        priority: e.g. 'err', 'warning', 'info'.
        follow: If True, don't limit lines (caller should stream; here we just cap high).

    Returns:
        (ok, logs_or_error)
    """
    validate_managed(service_name)
    unit = service_name if service_name.endswith(".service") else f"{service_name}.service"
    args: list[str] = ["-u", unit, "--no-pager"]

    if lines > 0 and not follow:
        args.extend(["-n", str(lines)])

    if since:
        args.extend(["--since", since])

    if until:
        args.extend(["--until", until])

    if priority:
        args.extend(["-p", priority])

    ok, out, err, rc = _journalctl(*args)
    return ok, (out + err).strip()


def get_logs_json(
    service_name: str,
    lines: int = 100,
) -> Tuple[bool, list]:
    """Retrieve logs as structured JSON lines if journalctl supports --output=json.

    Returns (ok, list_of_log_entries).
    """
    validate_managed(service_name)
    unit = service_name if service_name.endswith(".service") else f"{service_name}.service"
    args = ["-u", unit, "--no-pager", "-n", str(lines), "--output=json"]
    ok, out, err, rc = _journalctl(*args)
    if not ok:
        return False, []

    import json

    entries = []
    for line in out.strip().splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            entries.append(json.loads(line))
        except Exception:
            entries.append({"__RAW__": line})
    return True, entries

