"""Systemd .service file generator.

Generates valid unit files from structured Service model data.
No raw user-written text is used.
"""

import json
import textwrap
from typing import List, Optional

from app.models import Service


LINE_LENGTH_LIMIT = 2048


def _escape_value(value: str) -> str:
    """Basic escaping for systemd values.

    systemd accepts % specifiers; we do not allow them from user input.
    We only escape backslashes and newlines to keep lines valid.
    """
    value = value.replace("\\", "\\\\").replace("\n", "\\n")
    return value


def _join_env_vars(env_dict: dict) -> List[str]:
    """Convert env dict to systemd Environment='KEY=VAL' lines.

    We split into multiple Environment= lines to avoid overly long lines.
    """
    if not env_dict:
        return []
    lines = []
    current = ""
    for k, v in env_dict.items():
        pair = f"{_escape_value(k)}={_escape_value(v)}"
        if current and len(current) + len(pair) + 1 > LINE_LENGTH_LIMIT:
            lines.append(current)
            current = pair
        elif current:
            current += " " + pair
        else:
            current = pair
    if current:
        lines.append(current)
    return [f"Environment={line}" for line in lines]


def generate_service_file(service: Service) -> str:
    """Generate a complete .service file content from a Service model."""
    lines: List[str] = []

    # [Unit]
    lines.append("[Unit]")
    if service.description:
        lines.append(f"Description={_escape_value(service.description)}")
    else:
        lines.append(f"Description=Managed Python service: {service.name}")

    if service.after_targets:
        lines.append(f"After={_escape_value(service.after_targets)}")
    if service.wants_targets:
        lines.append(f"Wants={_escape_value(service.wants_targets)}")

    lines.append("")

    # [Service]
    lines.append("[Service]")
    lines.append(f"Type={service.service_type}")

    if service.run_user:
        lines.append(f"User={service.run_user}")
    if service.run_group:
        lines.append(f"Group={service.run_group}")

    lines.append(f"WorkingDirectory={_escape_value(service.working_directory)}")
    lines.append(f"ExecStart={_escape_value(service.exec_start)}")

    env_vars = {}
    if service.environment_variables:
        try:
            env_vars = json.loads(service.environment_variables)
        except Exception:
            env_vars = {}
    env_lines = _join_env_vars(env_vars)
    for el in env_lines:
        lines.append(el)

    if service.env_file_path:
        lines.append(f"EnvironmentFile={_escape_value(service.env_file_path)}")

    lines.append(f"Restart={service.restart_policy}")
    lines.append(f"RestartSec={service.restart_sec}")

    if service.timeout_start_sec is not None:
        lines.append(f"TimeoutStartSec={service.timeout_start_sec}")
    if service.timeout_stop_sec is not None:
        lines.append(f"TimeoutStopSec={service.timeout_stop_sec}")
    if service.kill_signal:
        lines.append(f"KillSignal={service.kill_signal}")
    if service.kill_mode:
        lines.append(f"KillMode={service.kill_mode}")

    lines.append(f"StandardOutput={service.standard_output}")
    lines.append(f"StandardError={service.standard_error}")

    # Security hardening
    if service.no_new_privileges:
        lines.append("NoNewPrivileges=true")
    if service.private_tmp:
        lines.append("PrivateTmp=true")
    if service.protect_system:
        lines.append(f"ProtectSystem={service.protect_system}")
    if service.protect_home:
        lines.append(f"ProtectHome={service.protect_home}")
    if service.read_write_paths:
        for p in service.read_write_paths.splitlines():
            p = p.strip()
            if p:
                lines.append(f"ReadWritePaths={_escape_value(p)}")
    if service.capability_bounding_set:
        lines.append(f"CapabilityBoundingSet={_escape_value(service.capability_bounding_set)}")
    if service.restrict_address_families:
        lines.append(f"RestrictAddressFamilies={_escape_value(service.restrict_address_families)}")

    lines.append("")

    # [Install]
    lines.append("[Install]")
    lines.append(f"WantedBy={service.wanted_by}")

    lines.append("")

    content = "\n".join(lines)
    return content


def generate_exec_start(
    python_executable: str,
    script_path: str,
    arguments: Optional[str],
) -> str:
    """Build the ExecStart string from parts.

    Args:
        python_executable: Full path to Python binary (from venv if applicable).
        script_path: Full path to the Python script.
        arguments: Optional JSON list of arguments.

    Returns:
        A single command string suitable for ExecStart.
    """
    parts = [python_executable, script_path]
    if arguments:
        try:
            args_list = json.loads(arguments)
            if isinstance(args_list, list):
                for a in args_list:
                    parts.append(str(a))
        except Exception:
            # If not valid JSON, ignore arguments
            pass
    # Basic quoting: if a part contains spaces, wrap in double quotes and escape existing quotes
    quoted = []
    for p in parts:
        if " " in p or "\t" in p or '"' in p:
            escaped = p.replace("\\", "\\\\").replace('"', '\\"')
            quoted.append(f'"{escaped}"')
        else:
            quoted.append(p)
    return " ".join(quoted)

