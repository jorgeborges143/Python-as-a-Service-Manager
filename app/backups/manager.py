"""Backup and restore manager for systemd service files.

- Automatic backup before edit/delete
- Timestamped filenames
- Restore from backup
- Cleanup old backups
"""

import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Tuple

from flask import current_app

from app.audit.logger import log_action


def _backup_dir() -> str:
    return current_app.config.get("BACKUP_DIR", "/var/lib/python-service-manager/backups")


def _ensure_backup_dir():
    d = _backup_dir()
    os.makedirs(d, exist_ok=True)
    return d


def _safe_service_name(name: str) -> str:
    """Normalize service name for filesystem use."""
    safe = name.strip().replace("..", "").replace("/", "_").replace("\\", "_")
    return safe


def list_backups(service_name: str) -> List[dict]:
    """Return backup metadata for a service, newest first."""
    d = _ensure_backup_dir()
    safe = _safe_service_name(service_name)
    prefix = f"{safe}_"
    items = []
    for fname in os.listdir(d):
        if fname.startswith(prefix) and fname.endswith(".service"):
            parts = fname[len(prefix):].rsplit(".service", 1)[0]
            # Expected: YYYYMMDD_HHMMSS
            fpath = os.path.join(d, fname)
            stat = os.stat(fpath)
            items.append(
                {
                    "filename": fname,
                    "service_name": service_name,
                    "timestamp_str": parts,
                    "created_at": datetime.fromtimestamp(stat.st_mtime).isoformat(),
                    "size": stat.st_size,
                }
            )
    items.sort(key=lambda x: x["timestamp_str"], reverse=True)
    return items


def create_backup(service_name: str, service_path: str, username: str = "system") -> Tuple[bool, str]:
    """Create a timestamped backup of a service file.

    Returns (success, backup_filename_or_error).
    """
    _ensure_backup_dir()
    safe = _safe_service_name(service_name)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_filename = f"{safe}_{ts}.service"
    backup_path = os.path.join(_backup_dir(), backup_filename)

    if not os.path.isfile(service_path):
        return False, f"Service file not found: {service_path}"

    try:
        shutil.copy2(service_path, backup_path)
        log_action(
            username=username,
            action="backup_created",
            target=service_name,
            result="success",
            details={"backup_file": backup_filename},
        )
        return True, backup_filename
    except Exception as exc:
        log_action(
            username=username,
            action="backup_created",
            target=service_name,
            result="failure",
            details={"error": str(exc)},
        )
        return False, str(exc)


def restore_backup(service_name: str, backup_filename: str, username: str = "system") -> Tuple[bool, str]:
    """Restore a service file from a backup.

    Returns (success, message).
    """
    d = _ensure_backup_dir()
    safe = _safe_service_name(service_name)
    expected_prefix = f"{safe}_"
    if not backup_filename.startswith(expected_prefix) or ".." in backup_filename:
        return False, "Invalid backup filename."

    backup_path = os.path.join(d, backup_filename)
    if not os.path.isfile(backup_path):
        return False, f"Backup not found: {backup_filename}"

    service_path = os.path.join(current_app.config["SERVICE_FILES_DIR"], f"{service_name}.service")

    try:
        shutil.copy2(backup_path, service_path)
        log_action(
            username=username,
            action="backup_restored",
            target=service_name,
            result="success",
            details={"backup_file": backup_filename},
        )
        return True, f"Restored from {backup_filename}"
    except Exception as exc:
        log_action(
            username=username,
            action="backup_restored",
            target=service_name,
            result="failure",
            details={"error": str(exc)},
        )
        return False, str(exc)


def delete_backup(service_name: str, backup_filename: str, username: str = "system") -> Tuple[bool, str]:
    """Delete a backup file.

    Returns (success, message).
    """
    d = _ensure_backup_dir()
    safe = _safe_service_name(service_name)
    expected_prefix = f"{safe}_"
    if not backup_filename.startswith(expected_prefix) or ".." in backup_filename:
        return False, "Invalid backup filename."

    backup_path = os.path.join(d, backup_filename)
    if not os.path.isfile(backup_path):
        return False, f"Backup not found: {backup_filename}"

    try:
        os.remove(backup_path)
        log_action(
            username=username,
            action="backup_deleted",
            target=service_name,
            result="success",
            details={"backup_file": backup_filename},
        )
        return True, f"Deleted {backup_filename}"
    except Exception as exc:
        log_action(
            username=username,
            action="backup_deleted",
            target=service_name,
            result="failure",
            details={"error": str(exc)},
        )
        return False, str(exc)

