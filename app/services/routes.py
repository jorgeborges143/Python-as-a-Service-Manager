"""Service management routes."""

import json
import os
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, current_app
from flask_login import login_required, current_user

from app import db
from app.models import Service
from app.services import manager as svc_mgr
from app.services import generator, parser
from app.services.validator import ValidationError
from app.systemd import service as systemd_svc
from app.systemd import journal as journal_svc
from app.backups import manager as backup_mgr
from app.audit.logger import log_action

services_bp = Blueprint("services", __name__, template_folder="../templates/services")


def _username() -> str:
    return current_user.username if current_user.is_authenticated else "anonymous"


@services_bp.route("/")
@login_required
def index():
    """List services with search/filter."""
    q = request.args.get("q", "").strip()
    status_filter = request.args.get("status", "").strip()

    query = Service.query
    if q:
        query = query.filter(
            db.or_(
                Service.name.ilike(f"%{q}%"),
                Service.description.ilike(f"%{q}%"),
            )
        )

    services = query.order_by(Service.name).all()

    # Enrich with runtime status
    units = {u["unit"]: u for u in systemd_svc.list_units()}
    for svc in services:
        unit = units.get(f"{svc.name}.service", {})
        svc._active = unit.get("active", "unknown")
        svc._sub = unit.get("sub", "unknown")

    if status_filter:
        services = [s for s in services if s._active == status_filter]

    return render_template("services/list.html", services=services, q=q, status_filter=status_filter)


@services_bp.route("/new", methods=["GET", "POST"])
@login_required
def new():
    """Create a new service."""
    if request.method == "POST":
        data = _form_to_dict(request.form)
        ok, msg, svc = svc_mgr.create_service(data)
        if ok:
            flash(msg, "success")
            return redirect(url_for("services.detail", id=svc.id))
        flash(msg, "danger")

    return render_template("services/form.html", service=None, mode="create", env_vars=[])


@services_bp.route("/<int:id>/edit", methods=["GET", "POST"])
@login_required
def edit(id):
    """Edit an existing service."""
    svc = Service.query.get_or_404(id)
    if request.method == "POST":
        data = _form_to_dict(request.form)
        ok, msg = svc_mgr.update_service(svc, data)
        flash(msg, "success" if ok else "danger")
        if ok:
            return redirect(url_for("services.detail", id=svc.id))

    # Pre-populate env vars for UI
    env_vars = []
    if svc.environment_variables:
        try:
            env_vars = [{"key": k, "value": v} for k, v in json.loads(svc.environment_variables).items()]
        except Exception:
            env_vars = []

    return render_template("services/form.html", service=svc, mode="edit", env_vars=env_vars)


@services_bp.route("/<int:id>/delete", methods=["POST"])
@login_required
def delete(id):
    """Delete a service."""
    svc = Service.query.get_or_404(id)
    ok, msg = svc_mgr.delete_service(svc)
    flash(msg, "success" if ok else "danger")
    return redirect(url_for("services.index"))


@services_bp.route("/<int:id>")
@login_required
def detail(id):
    """Service detail page."""
    svc = Service.query.get_or_404(id)
    active = systemd_svc.is_active(svc.name)
    enabled = systemd_svc.is_enabled(svc.name)
    status_text, _ = systemd_svc.status(svc.name)
    preview = generator.generate_service_file(svc)
    backups = backup_mgr.list_backups(svc.name)
    return render_template(
        "services/detail.html",
        service=svc,
        active=active,
        enabled=enabled,
        status_text=status_text,
        preview=preview,
        backups=backups,
    )


@services_bp.route("/<int:id>/start", methods=["POST"])
@login_required
def start(id):
    svc = Service.query.get_or_404(id)
    ok, msg = systemd_svc.start(svc.name)
    log_action(_username(), "start_service", svc.name, "success" if ok else "failure", {"message": msg})
    flash(f"Start: {msg}", "success" if ok else "danger")
    return redirect(url_for("services.detail", id=id))


@services_bp.route("/<int:id>/stop", methods=["POST"])
@login_required
def stop(id):
    svc = Service.query.get_or_404(id)
    ok, msg = systemd_svc.stop(svc.name)
    log_action(_username(), "stop_service", svc.name, "success" if ok else "failure", {"message": msg})
    flash(f"Stop: {msg}", "success" if ok else "danger")
    return redirect(url_for("services.detail", id=id))


@services_bp.route("/<int:id>/restart", methods=["POST"])
@login_required
def restart(id):
    svc = Service.query.get_or_404(id)
    ok, msg = systemd_svc.restart(svc.name)
    log_action(_username(), "restart_service", svc.name, "success" if ok else "failure", {"message": msg})
    flash(f"Restart: {msg}", "success" if ok else "danger")
    return redirect(url_for("services.detail", id=id))


@services_bp.route("/<int:id>/enable", methods=["POST"])
@login_required
def enable(id):
    svc = Service.query.get_or_404(id)
    ok, msg = systemd_svc.enable(svc.name)
    if ok:
        svc.is_enabled = True
        db.session.commit()
    log_action(_username(), "enable_service", svc.name, "success" if ok else "failure", {"message": msg})
    flash(f"Enable: {msg}", "success" if ok else "danger")
    return redirect(url_for("services.detail", id=id))


@services_bp.route("/<int:id>/disable", methods=["POST"])
@login_required
def disable(id):
    svc = Service.query.get_or_404(id)
    ok, msg = systemd_svc.disable(svc.name)
    if ok:
        svc.is_enabled = False
        db.session.commit()
    log_action(_username(), "disable_service", svc.name, "success" if ok else "failure", {"message": msg})
    flash(f"Disable: {msg}", "success" if ok else "danger")
    return redirect(url_for("services.detail", id=id))


@services_bp.route("/reload", methods=["POST"])
@login_required
def reload_daemon():
    ok, msg = systemd_svc.daemon_reload()
    log_action(_username(), "daemon_reload", "", "success" if ok else "failure", {"message": msg})
    flash(f"Daemon reload: {msg}", "success" if ok else "danger")
    return redirect(request.referrer or url_for("services.index"))


@services_bp.route("/<int:id>/logs")
@login_required
def logs(id):
    """View journalctl logs for a service."""
    svc = Service.query.get_or_404(id)
    lines = request.args.get("lines", "100")
    priority = request.args.get("priority", "")
    auto_refresh = request.args.get("auto_refresh", "0") == "1"

    try:
        lines_int = int(lines)
    except ValueError:
        lines_int = 100

    ok, output = journal_svc.get_logs(svc.name, lines=lines_int, priority=priority)
    log_action(_username(), "view_logs", svc.name, "success" if ok else "failure")

    return render_template(
        "services/logs.html",
        service=svc,
        logs=output,
        lines=lines,
        priority=priority,
        auto_refresh=auto_refresh,
    )


@services_bp.route("/<int:id>/download")
@login_required
def download(id):
    """Download the generated .service file."""
    svc = Service.query.get_or_404(id)
    content = generator.generate_service_file(svc)
    from flask import Response

    return Response(
        content,
        mimetype="text/plain",
        headers={"Content-Disposition": f'attachment; filename="{svc.name}.service"'},
    )


@services_bp.route("/<int:id>/preview")
@login_required
def preview(id):
    """AJAX endpoint for generated .service preview."""
    svc = Service.query.get_or_404(id)
    content = generator.generate_service_file(svc)
    return jsonify({"content": content})


@services_bp.route("/<int:id>/backups")
@login_required
def backups(id):
    svc = Service.query.get_or_404(id)
    backups = backup_mgr.list_backups(svc.name)
    return render_template("services/backups.html", service=svc, backups=backups)


@services_bp.route("/<int:id>/backups/restore", methods=["POST"])
@login_required
def restore_backup(id):
    svc = Service.query.get_or_404(id)
    filename = request.form.get("filename", "").strip()
    ok, msg = backup_mgr.restore_backup(svc.name, filename, _username())
    if ok:
        systemd_svc.daemon_reload()
    flash(msg, "success" if ok else "danger")
    return redirect(url_for("services.backups", id=id))


@services_bp.route("/<int:id>/backups/delete", methods=["POST"])
@login_required
def delete_backup_route(id):
    svc = Service.query.get_or_404(id)
    filename = request.form.get("filename", "").strip()
    ok, msg = backup_mgr.delete_backup(svc.name, filename, _username())
    flash(msg, "success" if ok else "danger")
    return redirect(url_for("services.backups", id=id))


@services_bp.route("/import", methods=["GET", "POST"])
@login_required
def import_service():
    if request.method == "POST":
        path = request.form.get("path", "").strip()
        name = request.form.get("name", "").strip() or None
        ok, msg, svc = svc_mgr.import_service(path, name)
        if ok and svc:
            flash(msg, "success")
            return redirect(url_for("services.detail", id=svc.id))
        flash(msg, "danger")
    return render_template("services/import.html")


@services_bp.route("/api/venv-info", methods=["POST"])
@login_required
def api_venv_info():
    """AJAX: return Python path and version for a given venv."""
    venv = request.json.get("venv", "").strip()
    found, path = svc_mgr.detect_venv_python(venv)
    version = svc_mgr.get_python_version(path) if found else ""
    packages = svc_mgr.get_venv_packages(venv) if found else ""
    return jsonify({
        "found": found,
        "python": path,
        "version": version,
        "packages": packages,
    })


def _form_to_dict(form) -> dict:
    """Convert a MultiDict to a plain dict with type coercion."""
    data = {}
    for key in form:
        val = form.getlist(key)
        if len(val) == 1:
            data[key] = val[0]
        else:
            data[key] = val

    # Parse repeatable env vars from JSON hidden field
    env_json = data.get("environment_variables_json", "")
    if env_json:
        try:
            env_list = json.loads(env_json)
            data["environment_variables"] = [(e["key"], e["value"]) for e in env_list if e.get("key")]
        except Exception:
            data["environment_variables"] = []
    else:
        data["environment_variables"] = []

    # Booleans
    for key in [
        "start_on_boot",
        "no_new_privileges",
        "private_tmp",
    ]:
        data[key] = data.get(key) in ("on", "true", "1", True)

    return data

