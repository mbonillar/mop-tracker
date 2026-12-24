"""Shared pytest fixtures."""

import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest
from flask import Flask
from flask.testing import FlaskClient

from mop_tracker import create_app
from mop_tracker.db import connect, db_session, init_db, init_users_db
from mop_tracker.services.user_service import create_user

TEST_USER = ("tester", "test-password-123")
TEST_ADMIN = ("boss", "admin-password-123")


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    """Fresh tracker SQLite file per test."""
    path = tmp_path / "test.db"
    init_db(path)
    return path


@pytest.fixture()
def users_db_path(tmp_path: Path) -> Path:
    """Fresh users SQLite file per test, with one user and one admin."""
    path = tmp_path / "users.db"
    init_users_db(path)
    with db_session(path) as conn:
        create_user(conn, TEST_USER[0], TEST_USER[1], "user")
        create_user(conn, TEST_ADMIN[0], TEST_ADMIN[1], "admin")
    return path


@pytest.fixture()
def conn(db_path: Path) -> Iterator[sqlite3.Connection]:
    """Open connection to the fresh tracker test database."""
    connection = connect(db_path)
    yield connection
    connection.close()


@pytest.fixture()
def users_conn(users_db_path: Path) -> Iterator[sqlite3.Connection]:
    """Open connection to the fresh users test database."""
    connection = connect(users_db_path)
    yield connection
    connection.close()


@pytest.fixture()
def app(db_path: Path, users_db_path: Path) -> Flask:
    """Flask app wired to temporary databases (no admin auto-seed)."""
    application = create_app(
        database_path=str(db_path),
        users_database_path=str(users_db_path),
        seed_admin=False,
    )
    application.config["TESTING"] = True
    return application


def login(client: FlaskClient, username: str, password: str) -> None:
    """Log a test client in through the real login route."""
    client.post("/login", data={"username": username, "password": password})


@pytest.fixture()
def anon_client(app: Flask) -> FlaskClient:
    """Client with no session — for testing the auth gate itself."""
    return app.test_client()


@pytest.fixture()
def client(app: Flask) -> FlaskClient:
    """Client logged in as a data user (most tests want this)."""
    test_client = app.test_client()
    login(test_client, *TEST_USER)
    return test_client


@pytest.fixture()
def admin_client(app: Flask) -> FlaskClient:
    """Client logged in as an admin."""
    test_client = app.test_client()
    login(test_client, *TEST_ADMIN)
    return test_client
