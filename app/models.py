"""SQLAlchemy models."""

from datetime import datetime
from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash

from app import db


class User(UserMixin, db.Model):
    """Admin user model."""

    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(20), default="admin", nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    last_login = db.Column(db.DateTime, nullable=True)

    def set_password(self, password: str):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    def __repr__(self):
        return f"<User {self.username}>"


class Service(db.Model):
    """Managed Python service model."""

    __tablename__ = "services"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(128), unique=True, nullable=False, index=True)
    description = db.Column(db.Text, nullable=True)

    # Paths
    working_directory = db.Column(db.String(512), nullable=False)
    script_path = db.Column(db.String(512), nullable=False)
    venv_path = db.Column(db.String(512), nullable=True)
    python_executable = db.Column(db.String(512), nullable=False)
    env_file_path = db.Column(db.String(512), nullable=True)

    # Execution
    exec_start = db.Column(db.Text, nullable=False)
    run_user = db.Column(db.String(80), nullable=False, default="root")
    run_group = db.Column(db.String(80), nullable=True)
    arguments = db.Column(db.Text, nullable=True)  # JSON list
    environment_variables = db.Column(db.Text, nullable=True)  # JSON dict

    # Systemd options
    after_targets = db.Column(db.String(256), nullable=True, default="network.target")
    wants_targets = db.Column(db.String(256), nullable=True)
    service_type = db.Column(db.String(20), nullable=False, default="simple")
    restart_policy = db.Column(db.String(20), nullable=False, default="on-failure")
    restart_sec = db.Column(db.Integer, nullable=False, default=5)
    timeout_start_sec = db.Column(db.Integer, nullable=True)
    timeout_stop_sec = db.Column(db.Integer, nullable=True)
    kill_signal = db.Column(db.String(20), nullable=True)
    kill_mode = db.Column(db.String(20), nullable=True)
    standard_output = db.Column(db.String(50), nullable=False, default="journal")
    standard_error = db.Column(db.String(50), nullable=False, default="journal")
    wanted_by = db.Column(db.String(50), nullable=False, default="multi-user.target")

    # Security hardening
    no_new_privileges = db.Column(db.Boolean, default=False, nullable=False)
    private_tmp = db.Column(db.Boolean, default=False, nullable=False)
    protect_system = db.Column(db.String(20), nullable=True)
    protect_home = db.Column(db.String(20), nullable=True)
    read_write_paths = db.Column(db.Text, nullable=True)
    capability_bounding_set = db.Column(db.String(256), nullable=True)
    restrict_address_families = db.Column(db.String(256), nullable=True)

    # State
    start_on_boot = db.Column(db.Boolean, default=True, nullable=False)
    is_enabled = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    # Store raw unsupported directives from import (read-only)
    raw_unsupported = db.Column(db.Text, nullable=True)

    def __repr__(self):
        return f"<Service {self.name}>"


class AuditLog(db.Model):
    """Audit log entries stored in DB as well as file."""

    __tablename__ = "audit_logs"

    id = db.Column(db.Integer, primary_key=True)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow, nullable=False, index=True)
    username = db.Column(db.String(80), nullable=False, index=True)
    action = db.Column(db.String(50), nullable=False, index=True)
    target = db.Column(db.String(256), nullable=True)
    result = db.Column(db.String(20), nullable=False)
    details = db.Column(db.Text, nullable=True)

    def __repr__(self):
        return f"<AuditLog {self.action} {self.target}>"


# Flask-Login user_loader
from app import login_manager

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

