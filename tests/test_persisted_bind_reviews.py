import re

import pytest

from app import create_app
from extensions import db
from models import ControlledScenario
from services.controlled_bind_scenario import BIND_SCENARIO


@pytest.fixture
def app(tmp_path):
    database_path = tmp_path / "reviews.sqlite"
    application = create_app(
        "testing",
        {"SQLALCHEMY_DATABASE_URI": f"sqlite:///{database_path}"},
    )
    with application.app_context():
        db.create_all()
        db.session.add(ControlledScenario(**BIND_SCENARIO))
        db.session.commit()
    return application


@pytest.fixture
def client(app):
    return app.test_client()


def test_development_requires_an_explicit_mysql_database_uri(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)

    with pytest.raises(RuntimeError, match="DATABASE_URL.*MySQL"):
        create_app("development")


def test_development_rejects_a_non_mysql_database_uri(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")

    with pytest.raises(RuntimeError, match="MySQL"):
        create_app("development")


def test_development_rejects_an_incomplete_mysql_database_uri(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "mysql://missing-database-host")

    with pytest.raises(RuntimeError, match="valid.*MySQL"):
        create_app("development")


def test_development_rejects_a_mysql_uri_with_an_invalid_port(monkeypatch):
    monkeypatch.setenv(
        "DATABASE_URL", "mysql://operator:secret@ci-keys.example:notaport/reviews"
    )

    with pytest.raises(RuntimeError, match="valid.*MySQL"):
        create_app("development")


def test_cli_initializes_and_idempotently_seeds_the_controlled_scenario(app):
    with app.app_context():
        db.session.add(
            ControlledScenario(
                key="existing-training-scenario",
                title="Existing scenario",
                description="Must survive initialization and seeding.",
                affected_system_name="existing-system",
                affected_system_role="Affected System",
                affected_system_context={"environment": "test"},
            )
        )
        db.session.commit()
    runner = app.test_cli_runner()

    initialized = runner.invoke(args=["init-db"])
    first_seed = runner.invoke(args=["seed-bind-scenario"])
    second_seed = runner.invoke(args=["seed-bind-scenario"])

    assert initialized.exit_code == 0
    assert "database schema initialized" in initialized.output.lower()
    assert first_seed.exit_code == 0
    assert second_seed.exit_code == 0
    with app.app_context():
        assert db.session.query(ControlledScenario).count() == 2
        scenario = db.session.scalar(
            db.select(ControlledScenario).filter_by(key="bind-unrestricted-recursion")
        )
        assert scenario.affected_system_name == "bind-lab"


def test_seed_rejects_conflicting_data_at_the_registered_scenario_key(app):
    with app.app_context():
        scenario = db.session.scalar(
            db.select(ControlledScenario).filter_by(key=BIND_SCENARIO["key"])
        )
        scenario.affected_system_name = "production-resolver"
        db.session.commit()

    result = app.test_cli_runner().invoke(args=["seed-bind-scenario"])

    assert result.exit_code != 0
    assert "conflicting data" in result.output
    with app.app_context():
        scenario = db.session.scalar(
            db.select(ControlledScenario).filter_by(key=BIND_SCENARIO["key"])
        )
        assert scenario.affected_system_name == "production-resolver"


def test_start_bind_review_requires_title_description_and_registered_scenario(client):
    response = client.post(
        "/reviews/new",
        data={
            "title": "  ",
            "description": "  ",
            "scenario": "invented-production-target",
        },
    )

    assert response.status_code == 422
    assert b"Title is required" in response.data
    assert b"Description is required" in response.data
    assert b"registered controlled-lab scenario" in response.data

    omitted = client.post(
        "/reviews/new",
        data={"title": "No scenario", "description": "Scenario field was omitted."},
    )
    assert omitted.status_code == 422
    assert b"registered controlled-lab scenario" in omitted.data


def test_created_review_appears_in_saved_list_and_detail(client):
    created = client.post(
        "/reviews/new",
        data={
            "title": "Campus resolver recursion review",
            "description": "Practice reviewing and restricting recursion in the local lab.",
            "scenario": BIND_SCENARIO["key"],
        },
        follow_redirects=False,
    )

    assert created.status_code == 303
    detail = client.get(created.headers["Location"])
    saved_reviews = client.get("/reviews")
    assert detail.status_code == 200
    assert saved_reviews.status_code == 200
    for response in (detail, saved_reviews):
        assert b"Campus resolver recursion review" in response.data
    assert b"Practice reviewing and restricting recursion" in detail.data
    assert b"bind-lab" in detail.data
    assert b"Setup" in detail.data
    assert b"Not yet concluded" in detail.data
    assert b"Change-Risk Review created" in detail.data
    assert b"Resume guided review" in detail.data


def test_saved_review_resumes_through_a_new_application_instance(app):
    client = app.test_client()
    created = client.post(
        "/reviews/new",
        data={
            "title": "Restart-safe BIND review",
            "description": "Resume this controlled scenario after the Flask app restarts.",
            "scenario": BIND_SCENARIO["key"],
        },
    )
    detail_url = created.headers["Location"]
    workflow_url = f"{detail_url}/workflow"
    workflow_page = client.get(workflow_url)
    start_token = re.search(
        rb'name="action" value="(br1\.[^"]+)"', workflow_page.data
    ).group(1)

    advanced = client.post(
        f"{workflow_url}/actions",
        data={"action": start_token.decode()},
        follow_redirects=True,
    )
    assert advanced.status_code == 200
    assert b"Inspect configuration and runtime evidence" in advanced.data

    database_uri = app.config["SQLALCHEMY_DATABASE_URI"]
    restarted_app = create_app(
        "testing", {"SQLALCHEMY_DATABASE_URI": database_uri}
    )
    restarted_client = restarted_app.test_client()

    resumed = restarted_client.get(workflow_url)
    saved_detail = restarted_client.get(detail_url)
    assert resumed.status_code == 200
    assert b"Inspect configuration and runtime evidence" in resumed.data
    assert b"Start controlled local lab" not in resumed.data
    assert b"Inspect" in saved_detail.data
    assert b"Not yet concluded" in saved_detail.data
