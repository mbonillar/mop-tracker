"""Admin blueprint: user management (admin role only).

Role enforcement happens in the global guard in ``create_app`` — by the
time a request reaches these handlers, it carries an admin session.
"""

import logging

from flask import Blueprint, render_template, request, session

from mop_tracker.db import get_users_db
from mop_tracker.services import user_service
from mop_tracker.services.user_service import UserError

log = logging.getLogger(__name__)

bp = Blueprint("admin", __name__, url_prefix="/admin")


def _users_table(error: str | None = None, message: str | None = None) -> str:
    return render_template(
        "partials/users_table.html",
        users=user_service.list_users(get_users_db()),
        current_user_id=session["user"]["id"],
        error=error,
        message=message,
    )


@bp.get("/")
def index() -> str:
    """Admin page: add-user form and the users table."""
    return render_template("admin.html", roles=user_service.ROLES)


@bp.get("/users")
def users_table() -> str:
    """HTMX partial: the users table."""
    return _users_table()


@bp.post("/users")
def add_user() -> str:
    """Create a user, then return the refreshed table (with error if any)."""
    try:
        user_service.create_user(
            get_users_db(),
            username=request.form.get("username", ""),
            password=request.form.get("password", ""),
            role=request.form.get("role", "user"),
        )
    except UserError as exc:
        return _users_table(error=str(exc))
    return _users_table()


@bp.post("/password")
def change_own_password() -> str:
    """Change the logged-in admin's password (for rotation)."""
    new_password = request.form.get("new_password", "")
    confirm = request.form.get("confirm_password", "")
    if new_password != confirm:
        return render_template(
            "partials/password_result.html", error="New passwords do not match."
        )
    try:
        user_service.change_password(
            get_users_db(),
            user_id=session["user"]["id"],
            current_password=request.form.get("current_password", ""),
            new_password=new_password,
        )
    except UserError as exc:
        return render_template("partials/password_result.html", error=str(exc))
    return render_template("partials/password_result.html", error=None)


@bp.post("/users/<int:user_id>/password")
def reset_user_password(user_id: int) -> str:
    """Admin reset of another user's forgotten password."""
    try:
        username = user_service.reset_password(
            get_users_db(),
            user_id=user_id,
            new_password=request.form.get("new_password", ""),
            acting_user_id=session["user"]["id"],
        )
    except UserError as exc:
        return _users_table(error=str(exc))
    return _users_table(message=f"Password reset for '{username}'. Share it with them securely.")


@bp.delete("/users/<int:user_id>")
def remove_user(user_id: int) -> str:
    """Delete a user, then return the refreshed table (with error if any)."""
    try:
        user_service.delete_user(
            get_users_db(), user_id, acting_user_id=session["user"]["id"]
        )
    except UserError as exc:
        return _users_table(error=str(exc))
    return _users_table()
