"""Audit logging module.

Logs all admin actions to both a structured file and the database.
"""

import os
import json
import logging
from datetime import datetime
from typing import Optional

from flask import current_app

from app import db
from app.models import AuditLog


def _get_file_handler() -> Optional[logging.Handler]:
    """Get or create a rotating file handler for audit logs."""
    path = current_app.config.get("AUDIT_LOG_PATH")
    if not path:
        return None
    os.makedirs(os.path.dirname(path), exist_ok=True)
    handler = logging.FileHandler(path, encoding="utf-8")
    handler.setLevel(logging.INFO)
    formatter = logging.Formatter("%(message)s")
    handler.setFormatter(formatter)
    return handler


def log_action(
    username: str,
    action: str,
    target: Optional[str] = None,
    result: str = "success",
    details: Optional[dict] = None,
):
    """Log an admin action to DB and file.

    Args:
        username: The user who performed the action.
        action: Short action name, e.g. 'create_service'.
        target: The affected entity, e.g. service name.
        result: 'success', 'failure', or 'denied'.
        details: Optional dictionary of extra context.
    """
    entry = AuditLog(
        username=username,
        action=action,
        target=target or "",
        result=result,
        details=json.dumps(details) if details else None,
    )
    db.session.add(entry)
    db.session.commit()

    # File log (structured JSON line)
    handler = _get_file_handler()
    if handler:
        logger = logging.getLogger("psm_audit")
        if not any(isinstance(h, logging.FileHandler) for h in logger.handlers):
            logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        line = json.dumps(
            {
                "timestamp": datetime.utcnow().isoformat() + "Z",
                "username": username,
                "action": action,
                "target": target,
                "result": result,
                "details": details,
            },
            default=str,
        )
        logger.info(line)

