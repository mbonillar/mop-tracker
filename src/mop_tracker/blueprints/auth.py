"""Auth blueprint: login and logout."""

import logging

from flask import Blueprint, Response, redirect, render_template, request, session, url_for

from mop_tracker.db import get_users_db
from mop_tracker.services import user_service

log = logging.getLogger(__name__)

bp = Blueprint("auth", __name__)


@bp.get("/login")
def login_form() -> str | Response:
    """Render the login page (or bounce to home if already logged in)."""
    if session.get("user"):
        return redirect(url_for("dashboard.index"))
    return render_template("login.html", error=None)


@bp.post("/login")
def login() -> str | Response:
    """Check credentials and start a session."""
    username = request.form.get("username", "")
    password = request.form.get("password", "")
    row = user_service.verify_credentials(get_users_db(), username, password)
    if row is None:
        return render_template("login.html", error="Invalid username or password."), 401

    session.clear()  # fresh session on login prevents fixation
    session["user"] = {"id": row["id"], "username": row["username"], "role": row["role"]}
    log.info("User %r logged in (role=%s)", row["username"], row["role"])

    if row["role"] == "admin":
        return redirect(url_for("admin.index"))
    return redirect(url_for("dashboard.index"))


@bp.post("/logout")
def logout() -> Response:
    """End the session."""
    session.clear()
    return redirect(url_for("auth.login_form"))
