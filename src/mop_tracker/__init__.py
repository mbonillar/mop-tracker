"""MOP Tracker — Flask application factory.

The factory pattern is like a food truck blueprint: you don't build one
truck and park it globally; you stamp out a configured truck on demand
(dev, test, prod), each with its own keys and pantry.
"""

import logging
from pathlib import Path

from flask import Flask, Response, abort, redirect, request, session, url_for

from mop_tracker.config import settings
from mop_tracker.db import init_db, init_users_db, register_db
from mop_tracker.services.user_service import ensure_admin_seed

# Endpoints reachable without a session (the building's public lobby).
_PUBLIC_ENDPOINTS = frozenset({"auth.login_form", "auth.login", "static"})


def create_app(
    database_path: str | None = None,
    users_database_path: str | None = None,
    seed_admin: bool = True,
) -> Flask:
    """Create and configure the Flask application.

    Args:
        database_path: Optional override for the tracker SQLite file (tests).
        users_database_path: Optional override for the users SQLite file (tests).
        seed_admin: Create the bootstrap admin account if none exists.

    Returns:
        A fully configured Flask app with blueprints registered.
    """
    logging.basicConfig(
        level=settings.log_level.upper(),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    app = Flask(__name__)
    app.config["SECRET_KEY"] = settings.secret_key
    app.config["DATABASE_PATH"] = database_path or str(settings.database_path)
    app.config["USERS_DATABASE_PATH"] = users_database_path or str(
        settings.users_database_path
    )
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

    init_db(Path(app.config["DATABASE_PATH"]))
    init_users_db(Path(app.config["USERS_DATABASE_PATH"]))
    if seed_admin:
        ensure_admin_seed(
            Path(app.config["USERS_DATABASE_PATH"]),
            settings.admin_username,
            settings.admin_password,
        )
    register_db(app)

    @app.before_request
    def require_login() -> Response | None:
        """Global gate: every route needs a session except the public lobby.

        Role split: 'admin' accounts manage users only; 'user' accounts work
        with tracker data only. Each role is bounced to its own home.
        """
        endpoint = request.endpoint or ""
        if endpoint in _PUBLIC_ENDPOINTS or endpoint.startswith("static"):
            return None

        user = session.get("user")
        if user is None:
            return redirect(url_for("auth.login_form"))

        is_admin_area = endpoint.startswith("admin.")
        if is_admin_area and user["role"] != "admin":
            abort(403)
        if not is_admin_area and endpoint != "auth.logout" and user["role"] == "admin":
            return redirect(url_for("admin.index"))
        return None

    from mop_tracker.blueprints.admin import bp as admin_bp
    from mop_tracker.blueprints.auth import bp as auth_bp
    from mop_tracker.blueprints.charts import bp as charts_bp
    from mop_tracker.blueprints.corrections import bp as corrections_bp
    from mop_tracker.blueprints.dashboard import bp as dashboard_bp
    from mop_tracker.blueprints.reviews import bp as reviews_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(reviews_bp)
    app.register_blueprint(corrections_bp)
    app.register_blueprint(charts_bp)

    return app
