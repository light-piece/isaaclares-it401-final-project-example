import click
from sqlalchemy import inspect, text

from extensions import db
from models import ControlledScenario
from services.controlled_bind_scenario import (
    BIND_SCENARIO,
    is_registered_bind_scenario,
)


def initialize_schema():
    db.create_all()
    review_columns = {
        column["name"]
        for column in inspect(db.engine).get_columns("change_risk_reviews")
    }
    if "operator_notes" not in review_columns:
        db.session.execute(
            text(
                "ALTER TABLE change_risk_reviews ADD COLUMN operator_notes TEXT"
            )
        )
        db.session.execute(
            text("UPDATE change_risk_reviews SET operator_notes = '' WHERE operator_notes IS NULL")
        )
        if db.engine.dialect.name == "mysql":
            db.session.execute(
                text(
                    "ALTER TABLE change_risk_reviews "
                    "MODIFY COLUMN operator_notes TEXT NOT NULL"
                )
            )
        db.session.commit()


def register_database_commands(app):
    @app.cli.command("seed-demo-data")
    def seed_demo_data_command():
        """Add the labeled educational corpus without replacing existing reviews."""
        from services.demo_data import seed_demo_reviews

        try:
            seed_demo_reviews(app)
        except RuntimeError as exc:
            db.session.rollback()
            raise click.ClickException(str(exc)) from None
        click.echo("Educational corpus ready: 12 fictional review fixtures and 5 bundled source records; existing work preserved.")

    @app.cli.command("init-db")
    def init_db_command():
        """Create missing database tables without deleting existing records."""
        initialize_schema()
        click.echo("Database schema initialized; existing records were preserved.")

    @app.cli.command("seed-bind-scenario")
    def seed_bind_scenario_command():
        """Add the registered controlled BIND scenario if it is absent."""
        initialize_schema()
        scenario = db.session.scalar(
            db.select(ControlledScenario).filter_by(key=BIND_SCENARIO["key"])
        )
        if scenario is None:
            db.session.add(ControlledScenario(**BIND_SCENARIO))
            db.session.commit()
            click.echo("Controlled BIND scenario seeded.")
        elif not is_registered_bind_scenario(scenario):
            raise click.ClickException(
                "The registered BIND scenario key already contains conflicting data; "
                "no records were changed."
            )
        else:
            click.echo("Controlled BIND scenario already exists; no records changed.")
