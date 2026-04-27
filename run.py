"""WSGI entry point for production server."""

import os
import sys
from app import create_app, db
from app.models import User

app = create_app(os.getenv("FLASK_CONFIG", "production"))


@app.cli.command("create-admin")
def create_admin():
    """Create an admin user via CLI."""
    import click
    username = click.prompt("Username")
    password = click.prompt("Password", hide_input=True, confirmation_prompt=True)
    user = User(username=username, role="admin")
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    click.echo(f"Admin user '{username}' created.")


if __name__ == "__main__":
    from gunicorn.app.wsgiapp import run as gunicorn_run
    sys.argv = ["gunicorn", "-c", "deploy/gunicorn.conf.py", "run:app"]
    gunicorn_run()

