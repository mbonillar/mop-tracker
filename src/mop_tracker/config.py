"""Application configuration loaded from environment variables.

Think of this module as the breaker panel for the app: every external knob
(database path, log level, secret key) has one labeled switch here, and
nothing else in the codebase reads the environment directly.
"""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed application settings bound to environment variables.

    Attributes:
        database_path: Filesystem path to the SQLite database file.
        secret_key: Flask session signing key.
        log_level: Root logging level name.
    """

    model_config = SettingsConfigDict(env_prefix="MOP_", env_file=".env", extra="ignore")

    database_path: Path = Path("data/mop_tracker.db")
    users_database_path: Path = Path("data/users.db")
    secret_key: str = "dev-only-change-me"
    log_level: str = "INFO"
    admin_username: str = "admin"
    admin_password: str | None = None


settings = Settings()
