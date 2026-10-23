import os

from flask import Flask
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

from config import config
from database_commands import register_database_commands
from extensions import db
from routes.main import register_routes


def create_app(config_name=None, config_overrides=None):
    config_name = config_name or os.environ.get("FLASK_ENV", "default")

    app = Flask(__name__)
    app.config.from_object(config[config_name])
    if app.config.get("DATABASE_REQUIRED"):
        database_url = os.environ.get("DATABASE_URL", "").strip()
        if not database_url:
            raise RuntimeError(
                "DATABASE_URL is required and must identify the configured MySQL database."
            )
        if not database_url.startswith(("mysql://", "mysql+pymysql://")):
            raise RuntimeError(
                "DATABASE_URL must be a MySQL connection URI for the configured database."
            )
        if database_url.startswith("mysql://"):
            database_url = database_url.replace("mysql://", "mysql+pymysql://", 1)
        try:
            parsed_url = make_url(database_url)
        except (ArgumentError, ValueError) as exc:
            raise RuntimeError(
                "DATABASE_URL must be a valid MySQL connection URI for the configured database."
            ) from exc
        if not all(
            (
                parsed_url.username,
                parsed_url.password,
                parsed_url.host,
                parsed_url.database,
            )
        ):
            raise RuntimeError(
                "DATABASE_URL must be a valid MySQL connection URI including username, password, host, and database."
            )
        app.config["SQLALCHEMY_DATABASE_URI"] = database_url
    if config_overrides:
        app.config.update(config_overrides)

    db.init_app(app)
    register_database_commands(app)

    register_routes(app)

    # The testing profile is also the documented local demonstration profile.
    # Give it an in-process SQLite schema so `FLASK_ENV=testing python app.py`
    # behaves like the test client instead of requiring a separate init command.
    if app.config.get("TESTING"):
        with app.app_context():
            db.create_all()

    return app


if __name__ == "__main__":
    app = create_app()
    app.run(debug=app.config.get("DEBUG", False))
