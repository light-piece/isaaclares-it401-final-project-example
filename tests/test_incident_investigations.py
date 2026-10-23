import pytest

from app import create_app
from extensions import db
from models import ChangeRiskReview, ControlledScenario, IncidentCase, InvestigationBrief, SearchTelemetry
from services.incident_investigation import AWS_NETWORK_CASE


@pytest.fixture
def app(tmp_path):
    application = create_app("testing", {"SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'a4.sqlite'}"})
    with application.app_context():
        db.create_all()
    return application


@pytest.fixture
def client(app):
    return app.test_client()


def start_case(client):
    response = client.post("/investigations", follow_redirects=False)
    assert response.status_code == 303
    with client.application.app_context():
        return db.session.scalar(db.select(IncidentCase))


def test_start_persists_reviewed_source_attributed_aws_snapshot(client):
    case = start_case(client)
    assert case.source_organization == "AWS"
    assert case.reviewed is True
    assert case.retrieved_at is not None
    response = client.get(f"/investigations/{case.id}")
    assert b"Original source" in response.data
    assert b"not a claim about your local Affected System" in response.data


def test_pawcket_humor_targets_reasoning_and_infrastructure_not_the_operator(client):
    response = client.get("/investigations")

    assert response.status_code == 200
    assert b"targets weak reasoning or suspicious infrastructure, not the Operator" in response.data
    assert b"Networks do not become safer" in response.data
    assert b"you are stupid" not in response.data.lower()
    assert b"your intelligence" not in response.data.lower()


def test_testing_app_startup_initializes_schema_for_manual_server_profile():
    application = create_app("testing")
    response = application.test_client().post("/investigations")
    assert response.status_code == 303


def test_search_normalizes_query_filters_and_records_telemetry(client):
    start_case(client)
    response = client.get("/investigations/search?q=+NETWORK+++TRAFFIC+&source=AWS&incident_type=Network&technology=storage&sort=relevance")
    assert response.status_code == 200
    assert b"AWS network traffic shift isolated storage nodes" in response.data
    assert b"Incident Case title match" in response.data
    with client.application.app_context():
        event = db.session.scalar(db.select(SearchTelemetry))
        assert event.normalized_query == "network traffic"
        assert event.filters["source"] == "AWS"


def test_search_rejects_empty_invalid_filters_and_bad_page(client):
    start_case(client)
    assert client.get("/investigations/search").status_code == 400
    assert client.get("/investigations/search?q=network&source=Invented").status_code == 400
    assert client.get("/investigations/search?q=network&page=0").status_code == 400


def test_search_supports_source_type_and_incident_type_relevance(client):
    start_case(client)
    response = client.get(
        "/investigations/search",
        query_string={"q": "network", "source_type": "Incident Evidence", "incident_type": "Network"},
    )

    assert response.status_code == 200
    assert b"Source type" in response.data
    assert b"AWS network traffic shift isolated storage nodes" in response.data
    assert b"Incident Evidence" in response.data


def test_search_ranks_repeated_change_risk_review_description_matches_deterministically(client):
    start_case(client)
    with client.application.app_context():
        scenario = ControlledScenario(
            key="evaluation",
            title="Evaluation scenario",
            description="Stored records for retrieval evaluation",
            affected_system_name="Evaluation system",
            affected_system_role="Test service",
            affected_system_context={},
        )
        db.session.add(scenario)
        db.session.flush()
        db.session.add_all([
            ChangeRiskReview(
                id="review-rollback-strong",
                scenario_id=scenario.id,
                title="Web App Deployment",
                description="Rollback package and rollback threshold are documented.",
                workflow_state={},
                affected_system_context={},
            ),
            ChangeRiskReview(
                id="review-rollback-weak",
                scenario_id=scenario.id,
                title="Change Review",
                description="Rollback package is documented.",
                workflow_state={},
                affected_system_context={},
            ),
        ])
        db.session.commit()

    with client.application.app_context():
        result = client.application.extensions["incident_investigation_service"].search("rollback")

    review_ids = [item.record.id for item in result.results if item.record_type == "Change-Risk Review"]
    assert review_ids == [
        "review-rollback-strong",
        "review-rollback-weak",
    ]


def test_search_rejects_long_queries_and_preserves_all_navigation_state(client):
    start_case(client)
    response = client.get("/investigations/search?q=" + ("network " * 80))
    assert response.status_code == 400
    assert b"too long" in response.data

    response = client.get(
        "/investigations/search?q=network&source=AWS&source_type=Incident+Evidence&incident_type=Network&technology=storage&sort=title"
    )
    assert response.status_code == 200
    assert b'name="source_type"' in response.data
    assert b'value="title" selected' in response.data


def test_search_reports_database_failure_without_traceback(client, monkeypatch):
    service = client.application.extensions["incident_investigation_service"]

    def fail(*args, **kwargs):
        raise RuntimeError("database offline")

    monkeypatch.setattr(service, "search", fail)
    response = client.get("/investigations/search?q=network")
    assert response.status_code == 503
    assert b"could not be completed" in response.data


def test_weak_lead_cannot_become_a_risk_finding(client):
    case = start_case(client)
    client.post(f"/investigations/{case.id}", data={"action": "discover"})
    client.post(f"/investigations/{case.id}", data={"action": "inspect"})
    response = client.post(f"/investigations/{case.id}", data={"action": "finding", "lead_strength": "weak"})
    assert response.status_code == 422
    assert b"cannot become a Risk Finding" in response.data
    assert b"not proof" in response.data


def test_happy_path_creates_a_source_linked_investigation_brief(client):
    case = start_case(client)
    client.post(f"/investigations/{case.id}", data={"action": "discover"})
    client.post(f"/investigations/{case.id}", data={"action": "inspect"})
    client.post(f"/investigations/{case.id}", data={"action": "explain"})
    client.post(f"/investigations/{case.id}", data={"action": "finding", "lead_strength": "credible", "uncertainty": "Local capacity is unknown."})
    client.post(f"/investigations/{case.id}", data={"action": "control", "preventative_control": "Test redundant capacity."})
    response = client.post(f"/investigations/{case.id}", data={"action": "brief", "change_ticket": "CHG-1051"}, follow_redirects=True)
    assert b"Investigation Brief" in response.data
    assert b"Local capacity is unknown" in response.data
    assert b"Test redundant capacity" in response.data
    with client.application.app_context():
        brief = db.session.scalar(db.select(InvestigationBrief))
        assert brief.incident_case_id == case.id
        assert brief.source_url == AWS_NETWORK_CASE["original_url"]
        assert brief.triggering_change == AWS_NETWORK_CASE["triggering_change"]
        assert brief.impact == AWS_NETWORK_CASE["impact"]
        assert brief.change_ticket == "CHG-1051"
        assert brief.associated_change_risk_level == "High"
        assert brief.associated_change_review_status == "Ready for Window"


def test_thin_evidence_ends_without_a_risk_finding_or_claim_of_safety(client):
    case = start_case(client)
    client.post(f"/investigations/{case.id}", data={"action": "discover"})
    client.post(f"/investigations/{case.id}", data={"action": "inspect"})
    client.post(f"/investigations/{case.id}", data={"action": "explain"})
    response = client.post(
        f"/investigations/{case.id}",
        data={"action": "finding", "lead_strength": "thin"},
    )

    assert response.status_code == 303
    response = client.get(f"/investigations/{case.id}")
    assert b"Insufficient evidence" in response.data
    assert b"does not establish safety, exposure, or approval" in response.data
    with client.application.app_context():
        assert db.session.scalar(db.select(InvestigationBrief)) is None


def test_investigation_does_not_change_the_associated_it_change(client):
    case = start_case(client)
    client.post(f"/investigations/{case.id}", data={"action": "discover"})
    client.post(f"/investigations/{case.id}", data={"action": "inspect"})
    client.post(f"/investigations/{case.id}", data={"action": "explain"})
    client.post(f"/investigations/{case.id}", data={"action": "finding", "lead_strength": "credible"})
    client.post(f"/investigations/{case.id}", data={"action": "control"})
    client.post(f"/investigations/{case.id}", data={"action": "brief", "change_ticket": "CHG-1051"})

    response = client.get("/explore")
    assert b"CHG-1051" in response.data
    assert b"Ready for Window" in response.data
    assert b"High Risk" in response.data


def test_import_holds_snapshot_until_operator_accepts_it(client):
    response = client.post("/investigations/import")
    assert response.status_code == 200
    assert b"Pending-Review" in response.data
    with client.application.app_context():
        case = db.session.scalar(db.select(IncidentCase))
        case_id = case.id
        assert case.review_status == "pending-review"
        assert case.reviewed is False
        assert client.get(f"/investigations/search?q=network").status_code == 200
        assert b"No reviewed Incident Cases matched" in client.get("/investigations/search?q=network").data
    response = client.post(f"/investigations/{case_id}/review", data={"decision": "accept"})
    assert response.status_code == 303
    with client.application.app_context():
        accepted = db.session.get(IncidentCase, case_id)
        assert accepted.review_status == "accepted"
        assert accepted.reviewed is True
    assert b"AWS network traffic shift isolated storage nodes" in client.get("/investigations/search?q=network").data


def test_import_is_idempotent_and_reject_keeps_case_out_of_search(client):
    first = client.post("/investigations/import")
    assert first.status_code == 200
    second = client.post("/investigations/import")
    assert second.status_code == 200
    with client.application.app_context():
        cases = db.session.scalars(db.select(IncidentCase)).all()
        assert len(cases) == 1
        case_id = cases[0].id
    response = client.post(f"/investigations/{case_id}/review", data={"decision": "reject"})
    assert response.status_code == 303
    assert b"No reviewed Incident Cases matched" in client.get("/investigations/search?q=network").data


def test_import_reports_malformed_and_unavailable_source_without_traceback(client):
    class MalformedAdapter:
        def acquire(self):
            return {"title": "missing the rest"}

    service = client.application.extensions["incident_investigation_service"]
    service.source_adapter = MalformedAdapter()
    response = client.post("/investigations/import")
    assert response.status_code == 503
    assert b"missing required fields" in response.data

    class UnavailableAdapter:
        def acquire(self):
            raise OSError("offline")

    service.source_adapter = UnavailableAdapter()
    response = client.post("/investigations/import")
    assert response.status_code == 503
    assert b"source is unavailable" in response.data
