"""User account management: creation, deletion, and credential checks.

Passwords are never stored — only salted hashes (Werkzeug's PBKDF2).
Think of it like a door lock: the database keeps a mold of the keyhole,
not a copy of the key, so even someone who steals the database can't
walk in the front door.
"""

import logging
import re
import secrets
import sqlite3
from pathlib import Path

from werkzeug.security import check_password_hash, generate_password_hash

from mop_tracker.db import db_session

log = logging.getLogger(__name__)

ROLES = ("admin", "user")
_USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,32}$")
MIN_PASSWORD_LENGTH = 8


class UserError(ValueError):
    """Base class for user-management failures (message is user-safe)."""


class DuplicateUserError(UserError):
    """Raised when the username is already taken."""


class LastAdminError(UserError):
    """Raised when deleting a user would leave zero admins."""


def _validate_new_user(username: str, password: str, role: str) -> None:
    if not _USERNAME_RE.match(username):
        raise UserError(
            "Username must be 3-32 characters: letters, digits, '_', '.', or '-'."
        )
    if len(password) < MIN_PASSWORD_LENGTH:
        raise UserError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")
    if role not in ROLES:
        raise UserError(f"Role must be one of: {', '.join(ROLES)}.")


def create_user(conn: sqlite3.Connection, username: str, password: str, role: str) -> int:
    """Create a user with a hashed password and return its id.

    Raises:
        UserError: On invalid username/password/role.
        DuplicateUserError: If the username already exists.
    """
    username = username.strip()
    _validate_new_user(username, password, role)
    try:
        cur = conn.execute(
            "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
            (username, generate_password_hash(password), role),
        )
    except sqlite3.IntegrityError as exc:
        raise DuplicateUserError(f"Username {username!r} already exists.") from exc
    log.info("Created %s account %r", role, username)
    return int(cur.lastrowid or 0)


def delete_user(conn: sqlite3.Connection, user_id: int, acting_user_id: int) -> None:
    """Delete a user, refusing self-deletion and removal of the last admin.

    Raises:
        UserError: If the user does not exist or is the acting user.
        LastAdminError: If deletion would leave no admin accounts.
    """
    if user_id == acting_user_id:
        raise UserError("You cannot delete the account you are logged in with.")

    row = conn.execute("SELECT role FROM users WHERE id = ?", (user_id,)).fetchone()
    if row is None:
        raise UserError("User not found.")

    if row["role"] == "admin":
        admins = conn.execute(
            "SELECT COUNT(*) AS n FROM users WHERE role = 'admin'"
        ).fetchone()["n"]
        if admins <= 1:
            raise LastAdminError("Cannot delete the last admin account.")

    conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
    log.warning("Deleted user id=%d", user_id)


def list_users(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Return all users (never the password hashes) for the admin page."""
    return conn.execute(
        "SELECT id, username, role, created_at FROM users ORDER BY role, username"
    ).fetchall()


def verify_credentials(
    conn: sqlite3.Connection, username: str, password: str
) -> sqlite3.Row | None:
    """Return the user row if username/password match, else None."""
    row = conn.execute(
        "SELECT id, username, password_hash, role FROM users WHERE username = ?",
        (username.strip(),),
    ).fetchone()
    if row is None or not check_password_hash(row["password_hash"], password):
        log.warning("Failed login attempt for username %r", username)
        return None
    return row


def change_password(
    conn: sqlite3.Connection,
    user_id: int,
    current_password: str,
    new_password: str,
) -> None:
    """Change a user's own password after re-verifying the current one.

    Re-checking the current password means a hijacked or unattended session
    can't be used to quietly take over the account — like a bank asking for
    your old PIN before letting you pick a new one.

    Raises:
        UserError: If the user is unknown, the current password is wrong,
            or the new password fails policy.
    """
    row = conn.execute(
        "SELECT username, password_hash FROM users WHERE id = ?", (user_id,)
    ).fetchone()
    if row is None:
        raise UserError("User not found.")
    if not check_password_hash(row["password_hash"], current_password):
        log.warning("Password change rejected for %r: wrong current password",
                    row["username"])
        raise UserError("Current password is incorrect.")
    if len(new_password) < MIN_PASSWORD_LENGTH:
        raise UserError(f"New password must be at least {MIN_PASSWORD_LENGTH} characters.")
    if new_password == current_password:
        raise UserError("New password must be different from the current one.")

    conn.execute(
        "UPDATE users SET password_hash = ? WHERE id = ?",
        (generate_password_hash(new_password), user_id),
    )
    log.info("Password changed for %r", row["username"])


def reset_password(
    conn: sqlite3.Connection,
    user_id: int,
    new_password: str,
    acting_user_id: int,
) -> str:
    """Admin override: set a user's password without knowing the old one.

    This is the locksmith path for "user forgot their password" — no old
    key required, but only for OTHER people's locks: admins rotating their
    own password must use ``change_password`` (which re-verifies identity).

    Returns:
        The username whose password was reset (for the confirmation message).

    Raises:
        UserError: If the user is unknown, is the acting admin, or the new
            password fails policy.
    """
    if user_id == acting_user_id:
        raise UserError(
            "Use the 'Change my password' form for your own account "
            "(it verifies your current password)."
        )
    row = conn.execute(
        "SELECT username FROM users WHERE id = ?", (user_id,)
    ).fetchone()
    if row is None:
        raise UserError("User not found.")
    if len(new_password) < MIN_PASSWORD_LENGTH:
        raise UserError(f"New password must be at least {MIN_PASSWORD_LENGTH} characters.")

    conn.execute(
        "UPDATE users SET password_hash = ? WHERE id = ?",
        (generate_password_hash(new_password), user_id),
    )
    log.warning("Password RESET for %r by admin id=%d", row["username"], acting_user_id)
    return str(row["username"])


def ensure_admin_seed(
    users_db_path: Path, admin_username: str, admin_password: str | None
) -> None:
    """Create the bootstrap admin account if no admin exists yet.

    If no password is configured (``MOP_ADMIN_PASSWORD``), a random one is
    generated and logged ONCE at WARNING level — copy it from the startup
    log and change it by replacing the account from the admin page.

    NOTE: this only runs when ZERO admin accounts exist. Changing
    ``MOP_ADMIN_PASSWORD`` later does nothing until all admin rows are
    removed from the users database (see TROUBLESHOOTING).
    """
    with db_session(users_db_path) as conn:
        admins = conn.execute(
            "SELECT COUNT(*) AS n FROM users WHERE role = 'admin'"
        ).fetchone()["n"]
        if admins:
            log.info(
                "Admin account already exists — bootstrap skipped "
                "(MOP_ADMIN_PASSWORD is ignored while an admin exists)"
            )
            return

        password = admin_password or secrets.token_urlsafe(12)
        generated = admin_password is None
        try:
            create_user(conn, admin_username, password, "admin")
        except DuplicateUserError:
            # Another gunicorn worker won the seeding race — that's fine.
            log.info("Bootstrap admin already created by a sibling worker")
            return
        except UserError as exc:
            # Configured credentials are invalid (e.g. password under 8
            # chars). Fall back to a generated password so the app still
            # boots, and shout about it.
            log.error("MOP_ADMIN_USERNAME/MOP_ADMIN_PASSWORD rejected: %s", exc)
            password = secrets.token_urlsafe(12)
            generated = True
            create_user(conn, "admin", password, "admin")

        if generated:
            log.warning(
                "Bootstrap admin %r created with GENERATED password: %s "
                "(set a valid MOP_ADMIN_PASSWORD, 8+ chars, to control this)",
                admin_username if admin_password is None else "admin",
                password,
            )
        else:
            log.info("Bootstrap admin %r created from MOP_ADMIN_PASSWORD", admin_username)
