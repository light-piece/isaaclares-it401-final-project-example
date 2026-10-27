"""A4 retrieval contracts: bounded SQL pages and usable search feedback."""
from html import unescape
import re
from urllib.parse import parse_qs, urlparse

import pytest
from sqlalchemy import event

from app import create_app
from extensions import db
from models import ChangeRiskReview, ControlledScenario, IncidentCase, SearchTelemetry
from services.incident_investigation import AWS_NETWORK_CASE


@pytest.fixture
def app():
    return create_app("testing")


def seed_pages(app):
    with app.app_context():
        scenario = ControlledScenario(key="a4-test", title="A4 fixture", description="Retrieval fixture",
            affected_system_name="test", affected_system_role="test", affected_system_context={})
        db.session.add(scenario)
        db.session.flush()
        for index in range(12):
            db.session.add(IncidentCase(**{**AWS_NETWORK_CASE, "title": f"Paging case {index:02}",
                "searchable_text": "paging network", "reviewed": True, "review_status": "accepted",
                "original_url": f"https://example.test/a4/{index}"}))
            db.session.add(ChangeRiskReview(id=f"paging-review-{index}", scenario_id=scenario.id,
                title=f"Paging review {index:02}", description="paging rollback",
                workflow_state={}, affected_system_context={}))
        db.session.commit()


def test_sql_ranks_and_limits_mixed_results_before_loading_records(app):
    seed_pages(app)
    with app.app_context():
        statements = []
        def capture(connection, cursor, statement, parameters, context, executemany):
            statements.append(statement.lower())
        event.listen(db.engine, "before_cursor_execute", capture)
        try:
            service = app.extensions["incident_investigation_service"]
            pages = [service.search("paging", sort="title", page=number) for number in (1, 2, 3)]
        finally:
            event.remove(db.engine, "before_cursor_execute", capture)
        assert [len(page.results) for page in pages] == [10, 10, 4]
        assert all(page.total == 24 and page.pages == 3 for page in pages)
        records = [(item.record_type, item.record.id) for page in pages for item in page.results]
        assert len(set(records)) == 24
        titles = [item.record.title for page in pages for item in page.results]
        assert titles == sorted(titles)
        assert len([sql for sql in statements if "limit" in sql and "offset" in sql]) == 3
        full_record_queries = [sql for sql in statements if "incident_cases.original_url" in sql or "change_risk_reviews.workflow_state" in sql]
        assert full_record_queries
        assert all(".id in (" in sql for sql in full_record_queries)


def test_previous_next_links_keep_all_active_search_parameters(app):
    seed_pages(app)
    client = app.test_client()
    params = dict(q="paging", source="AWS", source_type="Incident Evidence", incident_type="Network",
                  technology="storage", sort="title", page=1)
    first = client.get("/investigations/search", query_string=params).get_data(as_text=True)
    next_url = unescape(re.search(r'href="([^"]+)" rel="next"', first).group(1))
    assert parse_qs(urlparse(next_url).query) == {key: [str(value if key != "page" else 2)] for key, value in params.items()}
    second = client.get(next_url).get_data(as_text=True)
    previous_url = unescape(re.search(r'href="([^"]+)" rel="prev"', second).group(1))
    assert parse_qs(urlparse(previous_url).query)["page"] == ["1"]
    assert "Page 2 of 2" in second and "Showing 11–12" in second


def test_initial_empty_invalid_and_no_result_feedback_preserve_search_form(app):
    client = app.test_client()
    initial = client.get("/investigations/search")
    assert b"Enter a keyword to begin" in initial.data
    blank = client.get("/investigations/search?q=+++")
    assert blank.status_code == 200 and b"Your query is empty" in blank.data
    invalid = client.get("/investigations/search?q=network&page=abc")
    assert invalid.status_code == 400 and b"positive whole number" in invalid.data
    assert b'value="network"' in invalid.data and b"Search evidence" in invalid.data
    empty = client.get("/investigations/search?q=quantum+storage")
    assert b"No reviewed records matched" in empty.data
    with app.app_context():
        event_record = db.session.scalar(db.select(SearchTelemetry).where(SearchTelemetry.normalized_query == "quantum storage"))
        assert event_record.no_results and event_record.result_count == 0


def test_telemetry_failure_does_not_discard_results(app, monkeypatch):
    client = app.test_client()
    client.get("/investigations/search")
    with app.app_context():
        monkeypatch.setattr("routes.incident_evidence.seed_reviewed_catalog", lambda: None)
        def fail_commit():
            raise RuntimeError("telemetry unavailable")
        monkeypatch.setattr(db.session, "commit", fail_commit)
        response = client.get("/investigations/search?q=network")
        assert response.status_code == 200
        assert b"Search telemetry is unavailable; results are still here" in response.data
        assert b"AWS network traffic shift" in response.data


def test_like_wildcards_in_query_are_literal(app):
    response = app.test_client().get("/investigations/search", query_string={"q": "%_"})
    assert response.status_code == 200
    assert b"No reviewed records matched" in response.data
