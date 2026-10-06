from datetime import datetime, timezone
import re

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import SQLAlchemyError

from app import create_app
from extensions import db
from models import AuditEvent, ChangeRiskReview, ControlledScenario, EvidenceArtifact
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


def create_review(client, title="Campus resolver recursion review"):
    return client.post(
        "/reviews/new",
        data={
            "title": title,
            "description": "Practice reviewing and restricting recursion in the local lab.",
            "scenario": BIND_SCENARIO["key"],
        },
        follow_redirects=False,
    )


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


def test_init_db_adds_operator_notes_to_an_existing_review_table(app):
    with app.app_context():
        db.session.execute(text("ALTER TABLE change_risk_reviews DROP COLUMN operator_notes"))
        db.session.commit()
        assert "operator_notes" not in {
            column["name"] for column in inspect(db.engine).get_columns("change_risk_reviews")
        }

    initialized = app.test_cli_runner().invoke(args=["init-db"])

    assert initialized.exit_code == 0
    with app.app_context():
        assert "operator_notes" in {
            column["name"] for column in inspect(db.engine).get_columns("change_risk_reviews")
        }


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
    created = create_review(client)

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


def test_saved_review_interface_exposes_create_read_edit_and_delete_actions(client):
    created = create_review(client)

    saved_reviews = client.get("/reviews")
    detail = client.get(created.headers["Location"])

    assert b"Create saved review" in saved_reviews.data
    assert b"View review" in saved_reviews.data
    assert b"Edit review" in saved_reviews.data
    assert b"Delete review" in saved_reviews.data
    assert b"Edit review" in detail.data
    assert b"Delete review" in detail.data


def add_evidence(review_id, *, title, description, cve, kev=False):
    source_data = {
        "description": description,
        "source_url": f"https://nvd.nist.gov/vuln/detail/{cve}",
        "retrieved_at": "2026-10-01T12:00:00+00:00",
        "cvss_version": "3.1",
        "cvss_score": "7.5",
        "cvss_severity": "HIGH",
    }
    if kev:
        source_data["kev"] = {
            "vulnerability_name": "Known exploited example",
            "source_url": "https://www.cisa.gov/known-exploited-vulnerabilities-catalog",
        }
    db.session.add(
        EvidenceArtifact(
            review_id=review_id,
            title=title,
            description=description,
            source="NVD",
            source_url=source_data["source_url"],
            external_identifier=cve,
            retrieved_at=source_data["retrieved_at"],
            created_at=datetime(2026, 10, 1, 12, tzinfo=timezone.utc),
            source_data=source_data,
            query_context={"vendor": "ISC", "product": "BIND", "version": "9.18.24"},
            match_scope="exact-version",
        )
    )


def test_saved_reviews_support_combined_review_and_evidence_filters(app, client):
    completed = create_review(client, "Completed resolver review")
    recovered = create_review(client, "Recovered resolver review")
    completed_id = completed.headers["Location"].rsplit("/", 1)[-1]
    recovered_id = recovered.headers["Location"].rsplit("/", 1)[-1]
    with app.app_context():
        completed_review = db.session.get(ChangeRiskReview, completed_id)
        recovered_review = db.session.get(ChangeRiskReview, recovered_id)
        completed_review.workflow_stage = "complete"
        completed_review.outcome = "completed"
        recovered_review.workflow_stage = "complete-recovered"
        recovered_review.outcome = "recovered"
        add_evidence(
            completed_id,
            title="BIND recursion CVE",
            description="A vulnerability affecting recursive DNS service.",
            cve="CVE-2026-1111",
            kev=True,
        )
        add_evidence(
            recovered_id,
            title="Other resolver CVE",
            description="A different issue in the resolver.",
            cve="CVE-2026-2222",
        )
        db.session.commit()

    response = client.get(
        "/reviews?stage=complete&outcome=completed&source=CISA+KEV"
        "&evidence_type=known-exploitation&cve=CVE-2026-1111"
    )

    assert response.status_code == 200
    assert b"Completed resolver review" in response.data
    assert b"Recovered resolver review" not in response.data
    assert b"CVE-2026-1111" in response.data
    assert b"Retrieved: 2026-10-01T12:00:00+00:00" in response.data
    assert b'value="complete" selected' in response.data
    assert b'value="completed" selected' in response.data
    assert b'value="CISA KEV" selected' in response.data
    assert b'value="known-exploitation" selected' in response.data


def test_saved_reviews_searches_review_and_evidence_text_and_handles_empty_results(
    app, client
):
    first = create_review(client, "Resolver review for campus DNS")
    second = create_review(client, "Patch review for web servers")
    first_id = first.headers["Location"].rsplit("/", 1)[-1]
    second_id = second.headers["Location"].rsplit("/", 1)[-1]
    with app.app_context():
        add_evidence(
            first_id,
            title="BIND recursion evidence",
            description="Observed recursive DNS behavior in the lab.",
            cve="CVE-2026-3333",
        )
        add_evidence(
            second_id,
            title="Web server evidence",
            description="Observed package behavior on the web tier.",
            cve="CVE-2026-4444",
        )
        db.session.commit()

    evidence_match = client.get("/reviews?q=recursive+DNS")
    assert b"Resolver review for campus DNS" in evidence_match.data
    assert b"Patch review for web servers" not in evidence_match.data

    review_match = client.get("/reviews?q=campus+DNS")
    assert b"Resolver review for campus DNS" in review_match.data
    assert b"Patch review for web servers" not in review_match.data

    empty = client.get("/reviews?q=no+such+review+or+evidence")
    assert empty.status_code == 200
    assert b"No saved reviews match those filters." in empty.data


@pytest.mark.parametrize(
    "query",
    [
        "stage=unknown",
        "outcome=unknown",
        "source=unknown",
        "evidence_type=unknown",
    ],
)
def test_saved_reviews_reject_invalid_filter_values(client, query):
    response = client.get(f"/reviews?{query}")

    assert response.status_code == 400
    assert b"Unknown saved review filter" in response.data


def test_operator_can_edit_review_metadata_without_overriding_workflow_records(
    app, client
):
    created = create_review(client)
    detail_url = created.headers["Location"]
    review_id = detail_url.rsplit("/", 1)[-1]
    with app.app_context():
        review = db.session.get(ChangeRiskReview, review_id)
        original_workflow_state = review.workflow_state
        original_event_ids = [event.id for event in review.audit_events]

    updated = client.post(
        f"{detail_url}/edit",
        data={
            "title": "Restricted recursion practice review",
            "description": "Updated description for the controlled local lab.",
            "operator_notes": "Coordinate this exercise with the network-ops mentor.",
            "workflow_stage": "complete",
            "outcome": "passed",
            "workflow_state": '{"phase": "complete"}',
            "audit_events": "replace all events",
        },
        follow_redirects=False,
    )

    assert updated.status_code == 303
    with app.app_context():
        review = db.session.get(ChangeRiskReview, review_id)
        assert review.title == "Restricted recursion practice review"
        assert review.description == "Updated description for the controlled local lab."
        assert review.operator_notes == (
            "Coordinate this exercise with the network-ops mentor."
        )
        assert review.workflow_stage == "setup"
        assert review.outcome is None
        assert review.workflow_state == original_workflow_state
        assert [event.id for event in review.audit_events[:1]] == original_event_ids
        assert review.audit_events[-1].event_type == "review-metadata-edited"

    detail = client.get(detail_url)
    assert b"Restricted recursion practice review" in detail.data
    assert b"Coordinate this exercise with the network-ops mentor" in detail.data


def test_invalid_edit_retains_submitted_values_and_gives_specific_feedback(
    client,
):
    created = create_review(client)
    submitted_title = "x" * 161
    submitted_notes = "n" * 4001

    response = client.post(
        f'{created.headers["Location"]}/edit',
        data={
            "title": submitted_title,
            "description": "  ",
            "operator_notes": submitted_notes,
        },
    )

    assert response.status_code == 422
    assert b"Title must be 160 characters or fewer." in response.data
    assert b"Description is required." in response.data
    assert b"Operator notes must be 4000 characters or fewer." in response.data
    assert submitted_title.encode() in response.data
    assert submitted_notes.encode() in response.data


def test_delete_requires_named_confirmation_and_removes_only_selected_review(
    app, client
):
    selected = create_review(client, "Review selected for deletion")
    retained = create_review(client, "Review that must remain")
    selected_url = selected.headers["Location"]
    selected_id = selected_url.rsplit("/", 1)[-1]
    retained_id = retained.headers["Location"].rsplit("/", 1)[-1]
    with app.app_context():
        review = db.session.get(ChangeRiskReview, selected_id)
        review.audit_events.append(
            AuditEvent(event_type="evidence-inspected", message="Evidence retained here.")
        )
        db.session.commit()
        selected_event_ids = [event.id for event in review.audit_events]

    confirmation = client.get(f"{selected_url}/delete")

    assert confirmation.status_code == 200
    assert b"Review selected for deletion" in confirmation.data
    assert b"evidence, Verification Checks, and Audit Events" in confirmation.data
    assert b"Cancel and keep review" in confirmation.data
    assert client.get(selected_url).status_code == 200

    deleted = client.post(f"{selected_url}/delete", follow_redirects=False)

    assert deleted.status_code == 303
    with app.app_context():
        assert db.session.get(ChangeRiskReview, selected_id) is None
        assert db.session.get(ChangeRiskReview, retained_id) is not None
        assert db.session.scalars(
            db.select(AuditEvent).where(AuditEvent.id.in_(selected_event_ids))
        ).all() == []


def test_failed_edit_rolls_back_and_displays_recoverable_message(
    app, client, monkeypatch
):
    created = create_review(client, "Original review title")
    detail_url = created.headers["Location"]
    review_id = detail_url.rsplit("/", 1)[-1]

    def fail_commit():
        raise SQLAlchemyError("simulated database outage")

    monkeypatch.setattr(db.session, "commit", fail_commit)
    response = client.post(
        f"{detail_url}/edit",
        data={
            "title": "Title that must not persist",
            "description": "Description that must not persist.",
            "operator_notes": "Notes that must not persist.",
        },
    )

    assert response.status_code == 503
    assert b"Your previous data is still available; please try again." in response.data
    assert b"Traceback" not in response.data
    with app.app_context():
        review = db.session.get(ChangeRiskReview, review_id)
        assert review.title == "Original review title"
        assert review.description == (
            "Practice reviewing and restricting recursion in the local lab."
        )
        assert review.operator_notes == ""
        assert [event.event_type for event in review.audit_events] == ["review-created"]


def test_failed_create_rolls_back_and_retains_submitted_values(
    app, client, monkeypatch
):
    def fail_commit():
        raise SQLAlchemyError("simulated database outage")

    monkeypatch.setattr(db.session, "commit", fail_commit)
    response = client.post(
        "/reviews/new",
        data={
            "title": "Review pending database recovery",
            "description": "Keep these submitted details visible for another attempt.",
            "scenario": BIND_SCENARIO["key"],
        },
    )

    assert response.status_code == 503
    assert b"Review pending database recovery" in response.data
    assert b"Keep these submitted details visible" in response.data
    assert b"Your previous data is still available; please try again." in response.data
    assert b"Traceback" not in response.data
    with app.app_context():
        assert db.session.query(ChangeRiskReview).count() == 0


def test_failed_delete_rolls_back_and_keeps_review(app, client, monkeypatch):
    created = create_review(client, "Review preserved after delete failure")
    detail_url = created.headers["Location"]
    review_id = detail_url.rsplit("/", 1)[-1]

    def fail_commit():
        raise SQLAlchemyError("simulated database outage")

    monkeypatch.setattr(db.session, "commit", fail_commit)
    response = client.post(f"{detail_url}/delete")

    assert response.status_code == 503
    assert b"Your previous data is still available; please try again." in response.data
    assert b"Traceback" not in response.data
    with app.app_context():
        assert db.session.get(ChangeRiskReview, review_id) is not None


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


def workflow_action(client, workflow_url, **fields):
    page = client.get(workflow_url)
    token = re.search(rb'name="action" value="(br1\.[^"]+)"', page.data).group(1)
    return client.post(
        f"{workflow_url}/actions", data={"action": token.decode(), **fields},
        follow_redirects=True,
    )


def test_inspection_and_audit_events_survive_restart(app, client):
    detail_url = create_review(client).headers["Location"]
    workflow_url = f"{detail_url}/workflow"
    before = client.get(workflow_url)
    assert b"Unrestricted DNS recursion" not in before.data
    assert b"controlled learning simulation" in before.data.lower()
    started = workflow_action(client, workflow_url)
    assert b"dns-client sends DNS queries to bind-lab" in started.data
    inspected = workflow_action(client, workflow_url)
    assert b"Detected product/version" in inspected.data
    assert b"Provenance:" in inspected.data
    assert b"Captured:" in inspected.data
    restarted = create_app("testing", {"SQLALCHEMY_DATABASE_URI": app.config["SQLALCHEMY_DATABASE_URI"]}).test_client()
    assert b"BIND 9.18.24" in restarted.get(workflow_url).data
    detail = restarted.get(detail_url)
    assert b"product/version, and DNS behavior inspected" in detail.data
    assert b"Controlled local BIND lab started" in detail.data
    identified = workflow_action(restarted, workflow_url, finding="unrestricted-recursion")
    assert b"Why does unrestricted recursion matter?" in identified.data
    explained = workflow_action(restarted, workflow_url, explanation="Unrestricted recursion allows unintended clients to abuse service capacity.")
    assert b"Ansible inventory" in explained.data
    assert b"Risk Finding identified" in restarted.get(detail_url).data


def test_impact_review_and_approval_record_are_persisted_with_one_audit_transition(
    app, client
):
    detail_url = create_review(client).headers["Location"]
    workflow_url = f"{detail_url}/workflow"

    workflow_action(client, workflow_url)
    workflow_action(client, workflow_url)
    workflow_action(client, workflow_url, finding="unrestricted-recursion")
    workflow_action(
        client,
        workflow_url,
        explanation="Unrestricted recursion allows unintended clients to abuse service capacity.",
    )
    workflow_action(
        client,
        workflow_url,
        draft_intent="validate",
        inventory="[dns]\nbind-lab ansible_connection=local",
        remediation=(
            "- hosts: dns\n  tasks:\n    - lineinfile:\n"
            "        path: /etc/bind/named.conf.options\n"
            "        line: 'recursion no;'\n"
            "    - service:\n        name: bind9\n        state: reloaded"
        ),
        rollback_plan="Restore the saved BIND configuration, then verify recursive lookup behavior.",
    )
    reviewed = workflow_action(
        client,
        workflow_url,
        expected_impact="authoritative-available-recursion-refused",
        rollback_confirmation="reviewed",
    )
    assert b"Approve local lab change" in reviewed.data

    workflow_action(client, workflow_url, confirmation="local-lab")

    with app.app_context():
        review = db.session.get(ChangeRiskReview, detail_url.rsplit("/", 1)[-1])
        assert review.workflow_stage == "apply"
        assert review.workflow_state["approval_record"] == {
            "scope": "controlled local lab",
            "status": "approved",
            "purpose": "Run the registered BIND remediation command in the deterministic lab.",
        }
        assert review.workflow_state["expected_impact"] == (
            "authoritative-available-recursion-refused"
        )
        approval_event = review.audit_events[-1]
        assert approval_event.event_type == "workflow-transition"
        assert "Local lab remediation approved" in approval_event.message


def test_apply_persists_execution_evidence_and_audit_transition_in_one_commit(
    app, client
):
    detail_url = create_review(client).headers["Location"]
    workflow_url = f"{detail_url}/workflow"

    for fields in (
        {},
        {},
        {"finding": "unrestricted-recursion"},
        {"explanation": "Unrestricted recursion allows unintended clients to abuse service capacity."},
        {
            "draft_intent": "validate",
            "inventory": "[dns]\nbind-lab ansible_connection=local",
            "remediation": (
                "- hosts: dns\n  tasks:\n    - lineinfile:\n"
                "        path: /etc/bind/named.conf.options\n"
                "        line: 'recursion no;'\n"
                "    - service:\n        name: bind9\n        state: reloaded"
            ),
            "rollback_plan": "Restore the saved BIND configuration, then verify recursive lookup behavior.",
        },
        {
            "expected_impact": "authoritative-available-recursion-refused",
            "rollback_confirmation": "reviewed",
        },
        {"confirmation": "local-lab"},
    ):
        workflow_action(client, workflow_url, **fields)

    applied = workflow_action(
        client,
        workflow_url,
        command="ansible-playbook -i inventory.ini remediate-bind.yml",
    )
    assert b"Registered command" in applied.data
    assert b"DeterministicAnsibleExecutionAdapter" in applied.data
    assert b"Controlled local lab simulation" in applied.data

    with app.app_context():
        review = db.session.get(ChangeRiskReview, detail_url.rsplit("/", 1)[-1])
        evidence = review.workflow_state["execution_evidence"]
        assert evidence["command"] == "ansible-playbook -i inventory.ini remediate-bind.yml"
        assert evidence["purpose"] == review.workflow_state["approval_record"]["purpose"]
        assert evidence["outcome"].startswith("PLAY RECAP bind-lab")
        assert evidence["executed_at"]
        assert review.audit_events[-1].event_type == "workflow-transition"
        assert "Registered remediation applied" in review.audit_events[-1].message


def test_failed_workflow_commit_preserves_stage_and_audit(app, client, monkeypatch):
    detail_url = create_review(client).headers["Location"]
    workflow_url = f"{detail_url}/workflow"

    def fail_commit():
        db.session.flush()
        raise SQLAlchemyError("simulated transaction failure")

    monkeypatch.setattr(db.session, "commit", fail_commit)
    response = workflow_action(client, workflow_url)
    assert response.status_code == 503
    assert b"Your previous data is still available" in response.data
    assert b"Start controlled local lab" in client.get(workflow_url).data
    detail = client.get(detail_url)
    assert b"Controlled local BIND lab started" not in detail.data
    assert b"Setup" in detail.data


def test_replayed_inspection_explains_prerequisite_without_new_audit(client):
    detail_url = create_review(client).headers["Location"]
    workflow_url = f"{detail_url}/workflow"
    workflow_action(client, workflow_url)
    token = re.search(
        rb'name="action" value="(br1\.[^"]+)"', client.get(workflow_url).data
    ).group(1).decode()
    workflow_action(client, workflow_url)
    original_detail = client.get(detail_url).data
    rejected = client.post(f"{workflow_url}/actions", data={"action": token})
    assert rejected.status_code == 409
    assert b"Identify the Risk Finding supported by all four artifacts" in rejected.data
    assert client.get(detail_url).data == original_detail
