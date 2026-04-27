# Python Service Manager

A professional Bootstrap-based Flask web application that allows an administrator to manage Python scripts as Linux systemd services from a browser, without manually writing `.service` files.

## Overview

Python Service Manager (PSM) provides a secure, user-friendly interface for:

- Creating, editing, and deleting systemd services for Python applications
- Managing virtualenv-based Python executables
- Starting, stopping, restarting, enabling, and disabling services
- Viewing journalctl logs with filtering
- Automatic backups and rollback on failure
- Audit logging of all admin actions

## Screenshots

> Screenshots can be added here after deployment.

## Features

- **Authentication**: Secure login with hashed passwords and session management
- **Dashboard**: Service counts, system info, disk usage, systemd health
- **Service Management**: CRUD operations with form-based `.service` generation
- **Virtualenv Support**: Auto-detect Python executables and versions inside venvs
- **Security**: No `shell=True`, path traversal protection, dangerous directive blocking, safe subprocess usage
- **Backup & Restore**: Automatic timestamped backups before edits/deletes
- **Audit Logging**: All actions logged to file and database
- **Bootstrap 5 UI**: Responsive sidebar layout with cards, tables, modals, toasts, and tabs

## Installation

### 1. Clone and setup environment

```bash
cd /opt
sudo git clone <repo> python-service-manager
cd python-service-manager
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
# Edit .env and set SECRET_KEY, paths, and timezone
```

### 3. Create data directories

```bash
sudo mkdir -p /var/lib/python-service-manager/backups
sudo mkdir -p /var/log/python-service-manager
sudo mkdir -p /etc/systemd/system
```

### 4. Create first admin user

```bash
export FLASK_APP=run.py
flask create-admin
```

## Running in Production

### Gunicorn setup

```bash
cp deploy/gunicorn.example deploy/gunicorn.conf.py
# Adjust bind address and workers as needed
venv/bin/gunicorn -c deploy/gunicorn.conf.py run:app
```

### systemd setup for the app itself

```bash
sudo cp systemd/python-service-manager.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now python-service-manager
```

### Reverse proxy deployment (Nginx)

```bash
sudo cp deploy/nginx-reverse-proxy.example /etc/nginx/sites-available/psm
sudo ln -s /etc/nginx/sites-available/psm /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl reload nginx
```

## Safe Sudoers Configuration

The Flask app should NOT run as root. Use the provided `deploy/sudoers.example` to grant limited `systemctl` privileges to the app user.

```bash
sudo visudo -f /etc/sudoers.d/python-service-manager
# Paste contents from deploy/sudoers.example, replacing 'psm' with your app user
```

Ensure the app user can write to:
- The configured `SERVICE_FILES_DIR` (default `/etc/systemd/system`)
- The configured `BACKUP_DIR`
- The configured `AUDIT_LOG_PATH`

## Security Warnings

- The `SECRET_KEY` environment variable is **required** — the app will refuse to start without it.
- Run the app behind HTTPS (use Nginx or a load balancer with TLS termination).
- Keep the app user unprivileged; rely on sudo for systemctl only.
- Review audit logs regularly.
- Backup your database and service files.

## Troubleshooting

- **systemctl not found**: Ensure you are on a systemd-based Linux distribution.
- **Permission denied writing service files**: Check directory ownership and sudoers.
- **Validation failed on create/update**: Check paths and ensure `systemd-analyze` is available.
- **Database locked (SQLite)**: In production, consider migrating to PostgreSQL via `DATABASE_URL`.

## Backup and Restore Instructions

Backups are created automatically before edits and deletes. You can view and restore backups from the service detail page.

Manual backup directory: `/var/lib/python-service-manager/backups`

## Examples

### Running a Flask app from venv on boot

1. Create a new service.
2. Set working directory to `/opt/myapp`.
3. Set script path to `/opt/myapp/run.py`.
4. Set virtualenv path to `/opt/myapp/venv`.
5. Set user to `myapp`.
6. Enable "Start on boot".
7. Save and enable.

### Running a bot script with restart=always

1. Create a new service.
2. Set script path to `/opt/bot/main.py`.
3. Set restart policy to `always`.
4. Set restart delay to `5`.
5. Save and start.

### Running a worker script

1. Create a new service.
2. Set type to `simple`.
3. Set user to a dedicated unprivileged account.
4. Enable `NoNewPrivileges` and `PrivateTmp` for hardening.
5. Save and start.

## License

MIT

