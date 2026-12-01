"""Registration, login and logout (Flask-Login + Werkzeug password hashing)."""
from datetime import datetime
from urllib.parse import urlsplit

from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user

from app.extensions import db
from app.forms.auth import LoginForm, RegisterForm
from app.models import Role, User
from app.utils import log_activity

bp = Blueprint("auth", __name__, url_prefix="/auth")
DEFAULT_ROLE = "Staff"


def is_safe_next(target):
    """Only allow redirects to paths on this site (prevents open-redirect attacks)."""
    return bool(target) and urlsplit(target).netloc == "" and target.startswith("/")


@bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))
    form = RegisterForm()
    if form.validate_on_submit():
        user = User(name=form.name.data, email=form.email.data)
        user.set_password(form.password.data)
        role = db.session.scalar(db.select(Role).where(Role.name == DEFAULT_ROLE))
        if role:
            user.roles.append(role)
        db.session.add(user)
        db.session.flush()
        log_activity("created", user, f"New account registered: {user.email}")
        db.session.commit()
        flash("Account created. You can now log in.", "success")
        return redirect(url_for("auth.login"))          # Post-Redirect-Get
    return render_template("auth/register.html", form=form)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))
    form = LoginForm()
    if form.validate_on_submit():
        user = db.session.scalar(db.select(User).where(User.email == form.email.data))
        if user is None or not user.check_password(form.password.data):
            flash("Invalid email or password.", "danger")
        elif not user.active:
            flash("This account has been deactivated. Contact an administrator.", "danger")
        else:
            session.clear()                              # new session id on login (prevents fixation)
            session.permanent = True                     # lifetime = PERMANENT_SESSION_LIFETIME
            login_user(user, remember=form.remember.data)
            session["login_at"] = datetime.now().strftime("%d %b %Y %H:%M")
            user.last_login_at = datetime.now()
            log_activity("login", user, f"{user.email} logged in")
            db.session.commit()
            flash(f"Welcome back, {user.name}!", "success")
            next_url = request.args.get("next")
            return redirect(next_url if is_safe_next(next_url) else url_for("dashboard.index"))
    return render_template("auth/login.html", form=form)


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    log_activity("logout", current_user, f"{current_user.email} logged out")
    db.session.commit()
    logout_user()
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("auth.login"))
