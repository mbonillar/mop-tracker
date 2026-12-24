"""Tests for authentication, role separation, and admin user management."""

import sqlite3

import pytest
from flask.testing import FlaskClient
from tests.conftest import TEST_USER, login

from mop_tracker.services import user_service
from mop_tracker.services.user_service import (
    DuplicateUserError,
    LastAdminError,
    UserError,
)

# --- the gate ---------------------------------------------------------------

def test_anonymous_requests_redirect_to_login(anon_client: FlaskClient) -> None:
    for url in ("/", "/reviews/", "/corrections/", "/charts/pass-rate.png", "/admin/"):
        response = anon_client.get(url)
        assert response.status_code == 302, url
        assert "/login" in response.headers["Location"]


def test_login_page_is_public(anon_client: FlaskClient) -> None:
    assert anon_client.get("/login").status_code == 200


def test_wrong_password_rejected(anon_client: FlaskClient) -> None:
    response = anon_client.post(
        "/login", data={"username": TEST_USER[0], "password": "wrong-password"}
    )
    assert response.status_code == 401


def test_user_can_access_data_after_login(client: FlaskClient) -> None:
    assert client.get("/").status_code == 200


def test_logout_locks_the_door_again(client: FlaskClient) -> None:
    client.post("/logout")
    assert client.get("/").status_code == 302


# --- role separation ---------------------------------------------------------

def test_data_user_cannot_reach_admin_pages(client: FlaskClient) -> None:
    assert client.get("/admin/").status_code == 403


def test_admin_is_redirected_away_from_data_pages(admin_client: FlaskClient) -> None:
    response = admin_client.get("/")
    assert response.status_code == 302
    assert "/admin" in response.headers["Location"]


def test_admin_can_open_admin_page(admin_client: FlaskClient) -> None:
    response = admin_client.get("/admin/")
    assert response.status_code == 200
    assert b"Add user" in response.data


# --- admin user management ----------------------------------------------------

def test_admin_adds_and_removes_user(admin_client: FlaskClient) -> None:
    response = admin_client.post(
        "/admin/users",
        data={"username": "newtech", "password": "longenough1", "role": "user"},
    )
    assert b"newtech" in response.data

    table = admin_client.get("/admin/users")
    user_id = None
    for line in table.data.decode().splitlines():
        if "/admin/users/" in line and "hx-delete" in line:
            user_id = line.split("/admin/users/")[1].split('"')[0]
    assert user_id is not None

    response = admin_client.delete(f"/admin/users/{user_id}")
    assert b"newtech" not in response.data or b"flash-error" not in response.data


def test_new_user_can_log_in(admin_client: FlaskClient, anon_client: FlaskClient) -> None:
    admin_client.post(
        "/admin/users",
        data={"username": "fielduser", "password": "longenough1", "role": "user"},
    )
    login(anon_client, "fielduser", "longenough1")
    assert anon_client.get("/").status_code == 200


# --- password rotation ---------------------------------------------------------

def test_admin_changes_own_password_and_old_one_stops_working(
    admin_client: FlaskClient, anon_client: FlaskClient
) -> None:
    from tests.conftest import TEST_ADMIN

    response = admin_client.post(
        "/admin/password",
        data={
            "current_password": TEST_ADMIN[1],
            "new_password": "rotated-password-1",
            "confirm_password": "rotated-password-1",
        },
    )
    assert b"Password changed" in response.data

    old = anon_client.post(
        "/login", data={"username": TEST_ADMIN[0], "password": TEST_ADMIN[1]}
    )
    assert old.status_code == 401
    new = anon_client.post(
        "/login", data={"username": TEST_ADMIN[0], "password": "rotated-password-1"}
    )
    assert new.status_code == 302


def test_password_change_requires_correct_current_password(
    admin_client: FlaskClient,
) -> None:
    response = admin_client.post(
        "/admin/password",
        data={
            "current_password": "totally-wrong",
            "new_password": "rotated-password-1",
            "confirm_password": "rotated-password-1",
        },
    )
    assert b"Current password is incorrect" in response.data


def test_password_change_rejects_mismatched_confirmation(
    admin_client: FlaskClient,
) -> None:
    from tests.conftest import TEST_ADMIN

    response = admin_client.post(
        "/admin/password",
        data={
            "current_password": TEST_ADMIN[1],
            "new_password": "rotated-password-1",
            "confirm_password": "rotated-password-2",
        },
    )
    assert b"do not match" in response.data


def test_password_change_rejects_reusing_current(admin_client: FlaskClient) -> None:
    from tests.conftest import TEST_ADMIN

    response = admin_client.post(
        "/admin/password",
        data={
            "current_password": TEST_ADMIN[1],
            "new_password": TEST_ADMIN[1],
            "confirm_password": TEST_ADMIN[1],
        },
    )
    assert b"must be different" in response.data


# --- admin reset of a forgotten password ----------------------------------------

def _user_id_of(admin_client: FlaskClient, username: str) -> str:
    table = admin_client.get("/admin/users").data.decode()
    for chunk in table.split("<tr>"):
        if username in chunk and "/password" in chunk:
            return chunk.split("/admin/users/")[1].split("/password")[0]
    raise AssertionError(f"user {username!r} not found in table")


def test_admin_resets_forgotten_password(
    admin_client: FlaskClient, anon_client: FlaskClient
) -> None:
    user_id = _user_id_of(admin_client, TEST_USER[0])
    response = admin_client.post(
        f"/admin/users/{user_id}/password", data={"new_password": "fresh-start-99"}
    )
    assert b"Password reset for" in response.data

    old = anon_client.post(
        "/login", data={"username": TEST_USER[0], "password": TEST_USER[1]}
    )
    assert old.status_code == 401
    new = anon_client.post(
        "/login", data={"username": TEST_USER[0], "password": "fresh-start-99"}
    )
    assert new.status_code == 302


def test_admin_reset_rejects_short_password(admin_client: FlaskClient) -> None:
    user_id = _user_id_of(admin_client, TEST_USER[0])
    response = admin_client.post(
        f"/admin/users/{user_id}/password", data={"new_password": "short"}
    )
    assert b"at least 8" in response.data


def test_admin_cannot_reset_own_password_via_override(
    admin_client: FlaskClient, users_conn: sqlite3.Connection
) -> None:
    from tests.conftest import TEST_ADMIN

    admin_id = users_conn.execute(
        "SELECT id FROM users WHERE username = ?", (TEST_ADMIN[0],)
    ).fetchone()["id"]
    response = admin_client.post(
        f"/admin/users/{admin_id}/password", data={"new_password": "sneaky-rotation-1"}
    )
    assert b"Change my password" in response.data  # pointed to the proper form


# --- service-level rules -------------------------------------------------------

def test_duplicate_username_rejected(users_conn: sqlite3.Connection) -> None:
    with pytest.raises(DuplicateUserError):
        user_service.create_user(users_conn, TEST_USER[0], "validpassword", "user")


def test_short_password_rejected(users_conn: sqlite3.Connection) -> None:
    with pytest.raises(UserError, match="at least 8"):
        user_service.create_user(users_conn, "shortpw", "short", "user")


def test_cannot_delete_last_admin(users_conn: sqlite3.Connection) -> None:
    admin_id = users_conn.execute(
        "SELECT id FROM users WHERE role = 'admin'"
    ).fetchone()["id"]
    with pytest.raises(LastAdminError):
        user_service.delete_user(users_conn, admin_id, acting_user_id=999)


def test_cannot_delete_self(users_conn: sqlite3.Connection) -> None:
    admin_id = users_conn.execute(
        "SELECT id FROM users WHERE role = 'admin'"
    ).fetchone()["id"]
    with pytest.raises(UserError, match="logged in with"):
        user_service.delete_user(users_conn, admin_id, acting_user_id=admin_id)


def test_seed_skipped_when_admin_exists(users_db_path, caplog) -> None:  # type: ignore[no-untyped-def]
    import logging

    with caplog.at_level(logging.INFO):
        user_service.ensure_admin_seed(users_db_path, "admin", "validpassword99")
    assert "bootstrap skipped" in caplog.text


def test_seed_falls_back_when_configured_password_too_short(tmp_path, caplog) -> None:  # type: ignore[no-untyped-def]
    import logging

    from mop_tracker.db import connect, init_users_db

    path = tmp_path / "fresh_users.db"
    init_users_db(path)
    with caplog.at_level(logging.WARNING):
        user_service.ensure_admin_seed(path, "admin", "short")  # 5 chars: invalid
    assert "rejected" in caplog.text
    assert "GENERATED password" in caplog.text

    conn = connect(path)
    try:
        admins = conn.execute("SELECT COUNT(*) FROM users WHERE role='admin'").fetchone()[0]
        assert admins == 1  # app still boots with a usable admin
    finally:
        conn.close()


def test_passwords_are_hashed_not_stored(users_conn: sqlite3.Connection) -> None:
    row = users_conn.execute(
        "SELECT password_hash FROM users WHERE username = ?", (TEST_USER[0],)
    ).fetchone()
    assert TEST_USER[1] not in row["password_hash"]
