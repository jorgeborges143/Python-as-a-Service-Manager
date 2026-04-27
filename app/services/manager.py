"""High-level service manager.

Orchestrates CRUD, backups, systemd reload, and rollback.
"""

import json
import os
from typing import Optional, Tuple

from flask import current_app
from flask_login import current_user

from app import db
from app.models import Service
from app.services import generator, parser, validator
from app.services.validator import ValidationError
from app.systemd import service as systemd_svc
from app.backups import manager as backup_mgr
from app.audit.logger import log_action


def _username() -> str:
    return current_user.username if current_user.is_authenticated else "anonymous"


def detect_venv_python(venv_path: str) -> Tuple[bool, str]:
    """Detect the Python executable inside a virtualenv.

    Returns (found, path).
    """
    candidates = [
        os.path.join(venv_path, "bin", "python"),
        os.path.join(venv_path, "bin", "python3"),
    ]
    for c in candidates:
        if os.path.isfile(c):
            return True, c
    return False, ""


def get_venv_packages(venv_path: str) -> str:
    """Run pip freeze inside a venv and return the output.

    Returns empty string on failure.
    """
    pip_path = os.path.join(venv_path, "bin", "pip")
    if not os.path.isfile(pip_path):
        return ""
    try:
        import subprocess

        result = subprocess.run(
            [pip_path, "freeze"],
            capture_output=True,
            text=True,
            check=False,
        )
        return result.stdout if result.returncode == 0 else ""
    except Exception:
        return ""


def get_python_version(python_path: str) -> str:
    """Get Python version string from a Python executable."""
    try:
        import subprocess

        result = subprocess.run(
            [python_path, "--version"],
            capture_output=True,
            text=True,
            check=False,
        )
        return (result.stdout or result.stderr).strip()
    except Exception:
        return "Unknown"


def create_service(form_data: dict) -> Tuple[bool, str, Optional[Service]]:
    """Create a new managed service.

    Returns (success, message, service_or_none).
    """
    try:
        name = validator.normalize_service_name(form_data.get("name", ""))
        validator.validate_service_name_unique(name)
    except ValidationError as exc:
        return False, str(exc), None

    # Build model
    svc = _populate_service_from_form(Service(), form_data)
    svc.name = name

    # Generate file content
    content = generator.generate_service_file(svc)

    # Validate with systemd-analyze if available
    temp_path = os.path.abspath(os.path.join(current_app.config["SERVICE_FILES_DIR"], f"tmp_{name}.service"))
    try:
        with open(temp_path, "w", encoding="utf-8") as f:
            f.write(content)
        ok, verify_msg = systemd_svc.verify_service_file(temp_path)
        if not ok:
            return False, f"systemd verification failed: {verify_msg}", None
    except Exception as exc:
        return False, f"Failed to write temp file: {exc}", None
    finally:
        if os.path.isfile(temp_path):
            os.remove(temp_path)

    # Write final file
    ok, msg = systemd_svc.write_service_file(name, content)
    if not ok:
        return False, f"Failed to write service file: {msg}", None

    # Reload daemon
    reload_ok, reload_msg = systemd_svc.daemon_reload()
    if not reload_ok:
        # Clean up written file since systemd can't see it
        systemd_svc.remove_service_file(name)
        return False, f"Failed to reload systemd daemon: {reload_msg}", None

    # Enable if requested
    if svc.start_on_boot:
        en_ok, _ = systemd_svc.enable(name)
        svc.is_enabled = en_ok
    else:
        svc.is_enabled = False

    # Persist
    db.session.add(svc)
    db.session.commit()

    log_action(
        username=_username(),
        action="create_service",
        target=name,
        result="success",
    )
    return True, f"Service '{name}' created.", svc


def update_service(service: Service, form_data: dict) -> Tuple[bool, str]:
    """Update an existing service with automatic backup and rollback.

    Returns (success, message).
    """
    name = service.name
    service_path = os.path.join(current_app.config["SERVICE_FILES_DIR"], f"{name}.service")

    # Backup
    backup_ok, backup_file = backup_mgr.create_backup(name, service_path, _username())
    if not backup_ok:
        return False, f"Backup failed: {backup_file}"

    old_content = generator.generate_service_file(service)

    # Update model
    _populate_service_from_form(service, form_data)

    # Generate new content
    new_content = generator.generate_service_file(service)

    # Verify
    temp_path = os.path.abspath(os.path.join(current_app.config["SERVICE_FILES_DIR"], f"tmp_{name}.service"))
    try:
        with open(temp_path, "w", encoding="utf-8") as f:
            f.write(new_content)
        ok, verify_msg = systemd_svc.verify_service_file(temp_path)
        if not ok:
            # Rollback: restore old content
            with open(service_path, "w", encoding="utf-8") as f:
                f.write(old_content)
            systemd_svc.daemon_reload()
            return False, f"Verification failed; rolled back: {verify_msg}", None
    except Exception as exc:
        return False, f"Temp write error: {exc}", None
    finally:
        if os.path.isfile(temp_path):
            os.remove(temp_path)

    # Write final
    ok, msg = systemd_svc.write_service_file(name, new_content)
    if not ok:
        # Rollback
        with open(service_path, "w", encoding="utf-8") as f:
            f.write(old_content)
        systemd_svc.daemon_reload()
        return False, f"Write failed; rolled back: {msg}", None

    # Reload
    reload_ok, reload_msg = systemd_svc.daemon_reload()
    if not reload_ok:
        # Rollback
        with open(service_path, "w", encoding="utf-8") as f:
            f.write(old_content)
        systemd_svc.daemon_reload()
        return False, f"Reload failed; rolled back: {reload_msg}"

    # Re-enable/disable if boot flag changed
    if service.start_on_boot:
        en_ok, _ = systemd_svc.enable(name)
        service.is_enabled = en_ok
    else:
        dis_ok, _ = systemd_svc.disable(name)
        service.is_enabled = not dis_ok

    service.updated_at = db.func.now()
    db.session.commit()

    log_action(
        username=_username(),
        action="update_service",
        target=name,
        result="success",
    )
    return True, f"Service '{name}' updated."


def delete_service(service: Service) -> Tuple[bool, str]:
    """Delete a service with backup.

    Returns (success, message).
    """
    name = service.name
    service_path = os.path.join(current_app.config["SERVICE_FILES_DIR"], f"{name}.service")

    # Backup before delete
    backup_mgr.create_backup(name, service_path, _username())

    # Stop and disable
    systemd_svc.stop(name)
    systemd_svc.disable(name)

    # Remove file
    ok, msg = systemd_svc.remove_service_file(name)
    if not ok:
        return False, f"Failed to remove file: {msg}"

    # Reload
    systemd_svc.daemon_reload()

    # Delete from DB
    db.session.delete(service)
    db.session.commit()

    log_action(
        username=_username(),
        action="delete_service",
        target=name,
        result="success",
    )
    return True, f"Service '{name}' deleted."


def import_service(path: str, name: Optional[str] = None) -> Tuple[bool, str, Optional[Service]]:
    """Import an existing .service file.

    Returns (success, message, service_or_none).
    """
    result, error = parser.parse_service_file(path)
    if error:
        return False, error, None

    if not name:
        name = os.path.basename(path).replace(".service", "")

    try:
        name = validator.normalize_service_name(name)
        validator.validate_service_name_unique(name)
    except ValidationError as exc:
        return False, str(exc), None

    svc = Service(name=name)
    for k, v in result.data.items():
        if hasattr(svc, k):
            setattr(svc, k, v)

    # Fill defaults
    if not svc.python_executable:
        svc.python_executable = "/usr/bin/python3"
    if not svc.run_user:
        svc.run_user = "root"
    if not svc.service_type:
        svc.service_type = "simple"
    if not svc.restart_policy:
        svc.restart_policy = "on-failure"
    if svc.restart_sec is None:
        svc.restart_sec = 5

    # Copy into managed directory
    content = generator.generate_service_file(svc)
    ok, msg = systemd_svc.write_service_file(name, content)
    if not ok:
        return False, f"Failed to write imported file: {msg}", None

    reload_ok, reload_msg = systemd_svc.daemon_reload()
    if not reload_ok:
        systemd_svc.remove_service_file(name)
        return False, f"Failed to reload systemd daemon after import: {reload_msg}", None

    db.session.add(svc)
    db.session.commit()

    log_action(
        username=_username(),
        action="import_service",
        target=name,
        result="success",
    )
    return True, f"Imported '{name}'", svc


def _populate_service_from_form(svc: Service, data: dict) -> Service:
    """Populate a Service model from validated form data."""
    svc.description = (data.get("description") or "").strip()
    svc.working_directory = validator.validate_path("Working directory", data.get("working_directory", ""), must_exist=False)
    svc.script_path = validator.validate_path("Script path", data.get("script_path", ""), must_exist=False)
    svc.venv_path = validator.validate_venv(data.get("venv_path"), must_exist=False)

    # Determine Python executable
    if svc.venv_path:
        found, py = detect_venv_python(svc.venv_path)
        svc.python_executable = py if found else data.get("python_executable", "/usr/bin/python3")
    else:
        svc.python_executable = validator.validate_executable_path(data.get("python_executable", "/usr/bin/python3"), must_exist=False)

    svc.arguments = data.get("arguments", "")
    svc.env_file_path = data.get("env_file_path", "") or None
    svc.run_user = validator.validate_user(data.get("run_user", "root"))
    svc.run_group = validator.validate_group(data.get("run_group"))

    # Systemd options
    svc.after_targets = (data.get("after_targets") or "network.target").strip()
    svc.wants_targets = (data.get("wants_targets") or "").strip() or None
    svc.service_type = validator.validate_select_value("Type", data.get("service_type", "simple"), validator.ALLOWED_SERVICE_TYPES)
    svc.restart_policy = validator.validate_select_value("Restart", data.get("restart_policy", "on-failure"), validator.ALLOWED_RESTART_POLICIES)
    svc.restart_sec = int(data.get("restart_sec", 5))
    svc.timeout_start_sec = int(data["timeout_start_sec"]) if data.get("timeout_start_sec") else None
    svc.timeout_stop_sec = int(data["timeout_stop_sec"]) if data.get("timeout_stop_sec") else None
    svc.kill_signal = data.get("kill_signal") or None
    svc.kill_mode = data.get("kill_mode") or None
    svc.standard_output = data.get("standard_output", "journal")
    svc.standard_error = data.get("standard_error", "journal")
    svc.wanted_by = data.get("wanted_by", "multi-user.target")

    # Security
    svc.no_new_privileges = bool(data.get("no_new_privileges"))
    svc.private_tmp = bool(data.get("private_tmp"))
    svc.protect_system = data.get("protect_system") or None
    svc.protect_home = data.get("protect_home") or None
    svc.read_write_paths = data.get("read_write_paths") or None
    svc.capability_bounding_set = data.get("capability_bounding_set") or None
    svc.restrict_address_families = data.get("restrict_address_families") or None

    # Boot
    svc.start_on_boot = bool(data.get("start_on_boot", True))

    # Environment variables
    env_pairs = data.get("environment_variables", [])
    if isinstance(env_pairs, dict):
        env_pairs = list(env_pairs.items())
    elif isinstance(env_pairs, list):
        env_pairs = [(p.get("key", ""), p.get("value", "")) for p in env_pairs]
    env_dict = validator.validate_environment_variables(env_pairs)
    svc.environment_variables = json.dumps(env_dict) if env_dict else None

    # Build ExecStart
    svc.exec_start = generator.generate_exec_start(
        svc.python_executable,
        svc.script_path,
        svc.arguments,
    )

    return svc

