"""Parser for existing systemd .service files.

Extracts supported fields into a dict suitable for populating a Service model.
Unsupported directives are collected into a read-only block.
"""

import json
import os
import re
from pathlib import Path
from typing import Tuple

from app.services.validator import validate_directive_safety, ValidationError


class ParseResult:
    """Container for parsed service data."""

    def __init__(self):
        self.data = {}
        self.unsupported = []


# Mapping of systemd directive -> Service model field
DIRECTIVE_MAP = {
    "Description": "description",
    "User": "run_user",
    "Group": "run_group",
    "WorkingDirectory": "working_directory",
    "ExecStart": "exec_start",
    "Environment": "environment_variables",
    "EnvironmentFile": "env_file_path",
    "Restart": "restart_policy",
    "RestartSec": "restart_sec",
    "WantedBy": "wanted_by",
    "After": "after_targets",
    "Wants": "wants_targets",
    "Type": "service_type",
    "TimeoutStartSec": "timeout_start_sec",
    "TimeoutStopSec": "timeout_stop_sec",
    "KillSignal": "kill_signal",
    "KillMode": "kill_mode",
    "StandardOutput": "standard_output",
    "StandardError": "standard_error",
    "NoNewPrivileges": "no_new_privileges",
    "PrivateTmp": "private_tmp",
    "ProtectSystem": "protect_system",
    "ProtectHome": "protect_home",
    "ReadWritePaths": "read_write_paths",
    "CapabilityBoundingSet": "capability_bounding_set",
    "RestrictAddressFamilies": "restrict_address_families",
}

# Directives we intentionally ignore (not harmful, just not editable)
IGNORED_DIRECTIVES = {
    "Documentation",
    "Requires",
    "BindsTo",
    "PartOf",
    "Conflicts",
    "Before",
    "OnFailure",
    "OnSuccess",
    "StartLimitIntervalSec",
    "StartLimitBurst",
    "SuccessExitStatus",
    "RestartForceExitStatus",
    "RestartPreventExitStatus",
    "PermissionsStartOnly",
    "RootDirectoryStartOnly",
    "RemainAfterExit",
    "GuessMainPID",
    "PIDFile",
    "BusName",
    "NotifyAccess",
    "Sockets",
    "DBus",
    "OOMPolicy",
    "OOMScoreAdjust",
    "CPUAccounting",
    "MemoryAccounting",
    "IOAccounting",
    "TasksAccounting",
    "IPAccounting",
    "BlockIOAccounting",
    "Slice",
    "Delegate",
    "CPUShares",
    "StartupCPUShares",
    "CPUQuota",
    "MemoryLimit",
    "TasksMax",
    "DeviceAllow",
    "DevicePolicy",
    "ProtectKernelTunables",
    "ProtectKernelModules",
    "ProtectControlGroups",
    "RestrictRealtime",
    "RestrictSUIDSGID",
    "LockPersonality",
    "MemoryDenyWriteExecute",
    "UMask",
    "EnvironmentFilePre",
}


def _to_bool(value: str) -> bool:
    return value.lower() in {"true", "1", "yes", "on"}


def _parse_env_line(value: str) -> dict:
    """Parse systemd Environment= line(s) into a dict.

    Handles multiple space-separated KEY=VAL pairs.
    """
    env = {}
    # Very basic parsing; systemd supports quoting which we approximate
    tokens = re.findall(r'(?:[^\s"]|"(?:\\.|[^"])*")+', value)
    for token in tokens:
        token = token.strip().strip('"')
        if "=" in token:
            k, v = token.split("=", 1)
            env[k.strip()] = v.strip().strip('"')
    return env


def parse_service_file(path: str) -> Tuple[ParseResult, str]:
    """Parse a .service file.

    Returns (ParseResult, error_message).
    error_message is empty on success.
    """
    result = ParseResult()
    if not os.path.isfile(path):
        return result, f"File not found: {path}"

    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = f.read()
    except Exception as exc:
        return result, str(exc)

    # Safety scan
    try:
        validate_directive_safety(raw)
    except ValidationError as exc:
        return result, str(exc)

    env_accumulator = {}

    for line in raw.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or stripped.startswith(";"):
            continue
        if "=" not in stripped:
            continue
        directive, value = stripped.split("=", 1)
        directive = directive.strip()
        value = value.strip()

        # Handle list-append directives (+/-) by ignoring prefix for mapping
        base_directive = directive.lstrip("+-!")

        if base_directive in DIRECTIVE_MAP:
            field = DIRECTIVE_MAP[base_directive]
            if field in ("no_new_privileges", "private_tmp"):
                result.data[field] = _to_bool(value)
            elif field in ("restart_sec", "timeout_start_sec", "timeout_stop_sec"):
                try:
                    result.data[field] = int(value)
                except ValueError:
                    result.data[field] = value
            elif field == "environment_variables":
                env_accumulator.update(_parse_env_line(value))
            else:
                result.data[field] = value
        elif base_directive in IGNORED_DIRECTIVES:
            pass
        else:
            result.unsupported.append(f"{directive}={value}")

    if env_accumulator:
        result.data["environment_variables"] = json.dumps(env_accumulator)

    # Derive script_path and python_executable from ExecStart if possible
    exec_start = result.data.get("exec_start", "")
    if exec_start:
        parts = exec_start.split()
        if len(parts) >= 2:
            result.data["python_executable"] = parts[0]
            result.data["script_path"] = parts[1]
            if len(parts) > 2:
                result.data["arguments"] = json.dumps(parts[2:])

    return result, ""

