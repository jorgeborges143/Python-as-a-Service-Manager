"""Application configuration."""

import os
from datetime import timedelta

from dotenv import load_dotenv
load_dotenv()

basedir = os.path.abspath(os.path.dirname(__file__))


class Config:
    """Production configuration."""

    SECRET_KEY = os.environ.get("SECRET_KEY")
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", f"sqlite:///{os.path.join(basedir, '../python-service-manager.db')}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Paths
    SERVICE_FILES_DIR = os.environ.get("SERVICE_FILES_DIR", "/etc/systemd/system")
    BACKUP_DIR = os.environ.get("BACKUP_DIR", "/var/lib/python-service-manager/backups")
    AUDIT_LOG_PATH = os.environ.get("AUDIT_LOG_PATH", "/var/log/python-service-manager/audit.log")

    # systemd/journalctl sudo usage (default True for production)
    USE_SUDO = os.environ.get("USE_SUDO", "true").lower() in ("true", "1", "yes")

    # Security
    SESSION_LIFETIME_MINUTES = int(os.environ.get("SESSION_LIFETIME_MINUTES", "30"))
    PERMANENT_SESSION_LIFETIME = timedelta(minutes=SESSION_LIFETIME_MINUTES)
    MAX_CONTENT_LENGTH = int(os.environ.get("MAX_CONTENT_LENGTH", "16777216"))
    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = 3600

    # App
    APP_TITLE = os.environ.get("APP_TITLE", "Python Service Manager")
    TIMEZONE = os.environ.get("TIMEZONE", "UTC")

    DEBUG = False


class ProductionConfig(Config):
    """Production configuration."""
    pass


config_by_name = {
    "production": ProductionConfig,
    "default": ProductionConfig,
}

