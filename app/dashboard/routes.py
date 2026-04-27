"""Dashboard routes."""

import os
import platform
import sys
from datetime import datetime

from flask import Blueprint, render_template, current_app
from flask_login import login_required

from app.models import Service
from app.systemd import service as systemd_svc

import psutil

dashboard_bp = Blueprint("dashboard", __name__, template_folder="../templates")


@dashboard_bp.route("/")
@login_required
def index():
    """Admin dashboard with system and service stats."""
    total = Service.query.count()

    units = {u["unit"]: u for u in systemd_svc.list_units()}

    running = 0
    stopped = 0
    failed = 0
    enabled_count = 0
    disabled_count = 0

    for svc in Service.query.all():
        unit = units.get(f"{svc.name}.service", {})
        active = unit.get("active", "unknown")
        sub = unit.get("sub", "")

        if active == "active":
            running += 1
        elif active == "failed":
            failed += 1
        else:
            stopped += 1

        if svc.is_enabled:
            enabled_count += 1
        else:
            disabled_count += 1

    # System info
    hostname = platform.node()
    os_info = f"{platform.system()} {platform.release()}"
    systemd_ok = systemd_svc.is_systemd_available()
    python_version = sys.version

    # Disk usage
    service_dir = current_app.config["SERVICE_FILES_DIR"]
    backup_dir = current_app.config["BACKUP_DIR"]
    disk_info = {}
    for label, path in [("Services", service_dir), ("Backups", backup_dir)]:
        try:
            usage = psutil.disk_usage(path)
            disk_info[label] = {
                "total": _human_bytes(usage.total),
                "used": _human_bytes(usage.used),
                "free": _human_bytes(usage.free),
                "percent": usage.percent,
            }
        except Exception:
            disk_info[label] = {"total": "N/A", "used": "N/A", "free": "N/A", "percent": 0}

    # Last action result placeholder (simplified)
    last_action = "Ready"

    return render_template(
        "dashboard.html",
        total=total,
        running=running,
        stopped=stopped,
        failed=failed,
        enabled=enabled_count,
        disabled=disabled_count,
        last_action=last_action,
        hostname=hostname,
        os_info=os_info,
        systemd_ok=systemd_ok,
        python_version=python_version,
        disk_info=disk_info,
    )


def _human_bytes(n: int) -> str:
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if n < 1024.0:
            return f"{n:.1f} {unit}"
        n /= 1024.0
    return f"{n:.1f} PB"

