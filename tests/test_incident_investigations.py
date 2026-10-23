import pytest

from app import create_app
from extensions import db
from models import IncidentCase, InvestigationBrief, SearchTelemetry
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
    response = client.post(f"/investigations/{case.id}", data={"action": "brief"}, follow_redirects=True)
    assert b"Investigation Brief" in response.data
    assert b"Local capacity is unknown" in response.data
    assert b"Test redundant capacity" in response.data
    with client.application.app_context():
        brief = db.session.scalar(db.select(InvestigationBrief))
        assert brief.incident_case_id == case.id
