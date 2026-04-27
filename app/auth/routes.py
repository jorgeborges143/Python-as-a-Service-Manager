"""Authentication routes."""

from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_user, logout_user, login_required, current_user

from app import db
from app.models import User
from app.auth.forms import LoginForm
from app.audit.logger import log_action

auth_bp = Blueprint("auth", __name__, template_folder="../templates")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))

    form = LoginForm(request.form)
    if request.method == "POST" and form.validate():
        user = User.query.filter_by(username=form.username.data.strip()).first()
        if user and user.check_password(form.password.data):
            if not user.is_active:
                flash("Account is disabled.", "danger")
                log_action(user.username, "login", result="denied", details={"reason": "inactive"})
                return render_template("login.html", form=form)

            login_user(user, remember=False)
            user.last_login = db.func.now()
            db.session.commit()
            log_action(user.username, "login", result="success")
            next_page = request.args.get("next")
            return redirect(next_page or url_for("dashboard.index"))
        else:
            flash("Invalid username or password.", "danger")
            attempted = form.username.data.strip() if form.username.data else "unknown"
            log_action(attempted, "login", result="failure", details={"reason": "bad_credentials"})

    return render_template("login.html", form=form)


@auth_bp.route("/logout")
@login_required
def logout():
    log_action(current_user.username, "logout", result="success")
    logout_user()
    flash("You have been logged out.", "info")
    return redirect(url_for("auth.login"))

