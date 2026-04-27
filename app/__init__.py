"""
python-service-manager
Flask application factory.
"""

import os
from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect

# Extensions
db = SQLAlchemy()
login_manager = LoginManager()
csrf = CSRFProtect()


def create_app(config_name="production"):
    """Application factory pattern."""
    app = Flask(
        __name__,
        template_folder="templates",
        static_folder="static",
    )

    # Load configuration
    from app.config import config_by_name

    app.config.from_object(config_by_name.get(config_name, config_by_name["production"]))

    # Enforce required configuration
    if not app.config.get("SECRET_KEY"):
        raise RuntimeError("SECRET_KEY environment variable is required.")

    # Ensure instance paths exist
    os.makedirs(app.instance_path, exist_ok=True)

    # Ensure SQLite database directory exists
    db_uri = app.config.get("SQLALCHEMY_DATABASE_URI", "")
    if db_uri.startswith("sqlite:///"):
        db_path = db_uri.replace("sqlite:///", "")
        if not os.path.isabs(db_path):
            db_path = os.path.join(app.root_path, db_path)
        db_dir = os.path.dirname(db_path)
        if db_dir:
            os.makedirs(db_dir, exist_ok=True)

    # Ensure service files directory exists
    service_dir = app.config.get("SERVICE_FILES_DIR", "")
    if service_dir:
        os.makedirs(service_dir, exist_ok=True)

    # Ensure backup directory exists
    backup_dir = app.config.get("BACKUP_DIR", "")
    if backup_dir:
        os.makedirs(backup_dir, exist_ok=True)

    # Ensure audit log directory exists
    audit_path = app.config.get("AUDIT_LOG_PATH", "")
    if audit_path:
        audit_dir = os.path.dirname(audit_path)
        if audit_dir:
            os.makedirs(audit_dir, exist_ok=True)

    # Initialize extensions
    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    login_manager.login_view = "auth.login"
    login_manager.login_message = "Please log in to access this page."
    login_manager.login_message_category = "warning"

    # Register blueprints
    from app.auth.routes import auth_bp
    from app.dashboard.routes import dashboard_bp
    from app.services.routes import services_bp

    app.register_blueprint(auth_bp, url_prefix="/auth")
    app.register_blueprint(dashboard_bp, url_prefix="/dashboard")
    app.register_blueprint(services_bp, url_prefix="/services")

    # Root redirect
    @app.route("/")
    def index():
        from flask import redirect, url_for
        return redirect(url_for("dashboard.index"))

    # Error handlers
    from flask import render_template

    @app.errorhandler(404)
    def not_found(error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def internal_error(error):
        db.session.rollback()
        return render_template("errors/500.html"), 500

    # Create tables
    with app.app_context():
        db.create_all()

    return app

