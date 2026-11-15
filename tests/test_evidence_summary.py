import json

import pytest

from app import create_app
from extensions import db
from models import InvestigationRun


class ProviderResponse:
    status_code = 200

    def __init__(self, output):
        self.output = output

    def json(self):
        return {"candidates": [{"finishReason": "STOP", "content": {
            "parts": [{"text": json.dumps(self.output)}]}}]}


@pytest.fixture
def journey(tmp_path, monkeypatch):
    app = create_app("testing", {
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'summary.sqlite'}",
        "GEMINI_API_KEY": "controlled-test-key",
    })
    calls = []

    def transport(url, **kwargs):
        calls.append(kwargs["json"])
        context = json.loads(kwargs["json"]["contents"][0]["parts"][1]["text"])
        cause = context["sources"]["S1"]["cause"]
        output = {
            "incident_mechanism": {"status": "supported", "limitations": "Historical incident only.",
                "claims": [{"text": "The retained incident describes a network failure.",
                    "citations": [{"source": "S1", "field": "cause", "excerpt": cause}]}]},
            "supporting_guidance": {"status": "insufficient_evidence", "limitations": "No guidance transmitted.", "claims": []},
            "scope_differences": {"status": "insufficient_evidence", "limitations": "No local configuration retained.", "claims": []},
            "evidence_gaps": {"status": "insufficient_evidence", "limitations": "Local applicability is unknown.", "claims": []},
        }
        return ProviderResponse(output)

    monkeypatch.setattr("requests.post", transport)
    client = app.test_client()
    case_url = client.post("/investigations").headers["Location"]
    for action in ("discover", "inspect", "explain"):
        assert client.post(case_url, data={"action": action}).status_code == 303
    client.post(case_url, data={"action": "finding", "lead_strength": "credible"})
    client.post(case_url, data={"action": "control"})
    client.post(case_url, data={"action": "brief", "change_ticket": "CHG-1051"})
    with app.app_context():
        run = db.session.scalar(db.select(InvestigationRun))
        endpoint = f"/investigations/history/{run.id}/briefs/{run.state['brief_id']}/summary"
    return app, client, endpoint, calls, transport


def test_generate_persists_provenance_and_reopens_without_provider(journey):
    from models import EvidenceSummary

    app, client, endpoint, calls, _ = journey
    response = client.post(endpoint, follow_redirects=True)
    assert response.status_code == 200
    assert b"AI-generated Evidence Summary" in response.data
    assert b"retained curated evidence" in response.data
    assert b"No guidance transmitted" in response.data
    with app.app_context():
        saved = db.session.scalar(db.select(EvidenceSummary))
        assert saved.context["sources"]["S1"]["source_type"] == "Incident Evidence"
        assert saved.context["change"]["change_ticket"] == "CHG-1051"
        assert saved.source_mapping["S1"]["record_id"] is not None
        assert len(saved.input_fingerprint) == 64
        assert saved.provider == "gemini" and saved.model
        assert saved.created_at and saved.prompt_version and saved.schema_version and saved.context_version
        transmitted = json.dumps(saved.context)
        assert "risk_finding" not in transmitted and "explanation" not in transmitted
        assert saved.fixed_request
    app.config["GEMINI_API_KEY"] = None
    assert client.get(endpoint).status_code == 200
    assert len(calls) == 1


def summaries(app):
    from models import EvidenceSummary
    with app.app_context():
        return db.session.scalars(db.select(EvidenceSummary)).all()


@pytest.mark.parametrize("problem", ["json", "blank", "extra", "missing", "type", "status", "length", "source", "field", "excerpt", "unsupported_guidance"])
def test_invalid_output_is_rejected_without_success_or_storage(journey, monkeypatch, problem):
    app, client, endpoint, calls, transport = journey

    def invalid(url, **kwargs):
        response = transport(url, **kwargs)
        section = response.output["incident_mechanism"]
        if problem == "json":
            response.json = lambda: {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": "not JSON"}]}}]}
        elif problem == "blank":
            section["claims"][0]["text"] = " "
        elif problem == "extra":
            section["unexpected"] = "not permitted"
        elif problem == "missing":
            del response.output["evidence_gaps"]
        elif problem == "type":
            section["claims"] = "not a list"
        elif problem == "status":
            section["status"] = "approved"
        elif problem == "length":
            section["claims"][0]["text"] = "x" * 1201
        elif problem == "unsupported_guidance":
            response.output["supporting_guidance"] = section.copy()
        else:
            section["claims"][0]["citations"][0][problem] = "invented-reference-or-excerpt"
        return response

    monkeypatch.setattr("requests.post", invalid)
    response = client.post(endpoint)
    assert response.status_code == 422
    assert b"No Evidence Summary was saved" in response.data
    assert b"AI-generated Evidence Summary" not in response.data
    assert not summaries(app)


@pytest.mark.parametrize("failure", ["missing_key", "quota", "http", "timeout", "network", "empty", "refused", "truncated", "unexpected"])
def test_provider_failure_is_safe_and_unsaved(journey, monkeypatch, failure):
    import requests

    app, client, endpoint, calls, _ = journey
    if failure == "missing_key":
        app.config["GEMINI_API_KEY"] = None

    def unavailable(*args, **kwargs):
        if failure in ("timeout", "network", "unexpected"):
            error = {"timeout": requests.Timeout, "network": requests.ConnectionError, "unexpected": RuntimeError}[failure]
            raise error("PRIVATE PROVIDER DETAILS")
        response = ProviderResponse({})
        if failure in ("quota", "http"):
            response.status_code = 429 if failure == "quota" else 403
        elif failure == "empty":
            response.json = lambda: {"candidates": []}
        else:
            response.json = lambda: {"candidates": [{"finishReason": "SAFETY" if failure == "refused" else "MAX_TOKENS"}]}
        return response

    monkeypatch.setattr("requests.post", unavailable)
    response = client.post(endpoint)
    assert response.status_code in (422, 503)
    assert b"PRIVATE PROVIDER DETAILS" not in response.data
    assert b"AI-generated Evidence Summary" not in response.data
    if failure == "quota":
        assert b"quota limit" in response.data
    assert not summaries(app)


@pytest.mark.parametrize("problem", ["empty", "unsuitable", "field_bound", "total_bound", "source_bound"])
def test_missing_or_excessive_context_prevents_provider_call(journey, problem):
    app, client, endpoint, calls, _ = journey
    with app.app_context():
        run = db.session.scalar(db.select(InvestigationRun))
        state = dict(run.state)
        snapshot = dict(state["evidence_snapshot"])
        if problem == "empty":
            snapshot["cause"] = ""
        elif problem == "unsuitable":
            snapshot["source_type"] = "Industry Guidance"
        elif problem == "field_bound":
            snapshot["cause"] = "x" * 4001
        elif problem == "total_bound":
            app.config["SUMMARY_MAX_CONTEXT_CHARS"] = 10
        else:
            app.config["SUMMARY_MAX_SOURCES"] = 0
        state["evidence_snapshot"] = snapshot
        run.state = state
        db.session.commit()
    assert client.post(endpoint).status_code == 422
    assert not calls and not summaries(app)


def test_browser_isolation_and_run_brief_binding_prevent_calls(journey):
    app, client, endpoint, calls, _ = journey
    stranger = app.test_client()
    assert stranger.post(endpoint).status_code == 404
    assert stranger.get(endpoint).status_code == 404
    assert client.post(endpoint.replace("/briefs/1/", "/briefs/999/")).status_code == 409
    with app.app_context():
        run = db.session.scalar(db.select(InvestigationRun))
        run.state = {**run.state, "stage": "brief-ready"}
        db.session.commit()
    assert client.post(endpoint).status_code == 409
    assert not calls


def test_saved_output_is_browser_owned_and_escaped(journey, monkeypatch):
    app, client, endpoint, calls, transport = journey

    def script_output(url, **kwargs):
        response = transport(url, **kwargs)
        response.output["incident_mechanism"]["claims"][0]["text"] = '<script>alert("untrusted")</script>'
        return response

    monkeypatch.setattr("requests.post", script_output)
    response = client.post(endpoint, follow_redirects=True)
    assert response.status_code == 200
    assert b"&lt;script&gt;" in response.data
    assert b'<script>alert("untrusted")</script>' not in response.data
    assert app.test_client().get(endpoint).status_code == 404
    assert app.test_client().post(endpoint).status_code == 404
    assert len(calls) == 1


def test_retained_revision_and_saved_framing_ignore_newer_source_and_json(journey):
    from models import IncidentCase, InvestigationBrief

    app, client, endpoint, calls, _ = journey
    with app.app_context():
        run = db.session.scalar(db.select(InvestigationRun))
        snapshot = dict(run.state["evidence_snapshot"])
        original_cause = snapshot["cause"]
        snapshot["revision_id"] = 17
        snapshot["explanation"] = "EXCLUDED PAWCKET INSTRUCTIONS"
        snapshot["risk_finding"] = "EXCLUDED PREWRITTEN CONCLUSION"
        run.state = {**run.state, "evidence_snapshot": snapshot}
        case = db.session.get(IncidentCase, run.incident_case_id)
        case.cause = "NEWER MUTABLE SOURCE"
        brief = db.session.get(InvestigationBrief, run.state["brief_id"])
        brief.associated_change_title = "Saved sanitized framing"
        db.session.commit()
    assert client.post(endpoint).status_code == 303
    saved = summaries(app)[0]
    assert saved.context["sources"]["S1"]["cause"] == original_cause
    assert saved.source_mapping["S1"]["revision_id"] == 17
    assert saved.context["change"]["associated_change_title"] == "Saved sanitized framing"
    assert "EXCLUDED" not in json.dumps(calls)
    assert "NEWER MUTABLE SOURCE" not in json.dumps(calls)


def test_database_write_failure_rolls_back_and_preserves_previous_summary(journey):
    from sqlalchemy import event
    from sqlalchemy.exc import SQLAlchemyError
    from models import EvidenceSummary

    app, client, endpoint, calls, _ = journey
    assert client.post(endpoint).status_code == 303

    def fail_write(*args):
        raise SQLAlchemyError("PRIVATE DATABASE DETAILS")

    event.listen(EvidenceSummary, "before_insert", fail_write)
    try:
        response = client.post(endpoint)
    finally:
        event.remove(EvidenceSummary, "before_insert", fail_write)
    assert response.status_code == 503
    assert b"No new summary was saved" in response.data
    assert b"PRIVATE DATABASE DETAILS" not in response.data
    assert len(summaries(app)) == 1
    assert client.get(endpoint).status_code == 200
    assert len(calls) == 2


def test_database_read_failure_has_safe_response(journey):
    from sqlalchemy import event
    from sqlalchemy.exc import SQLAlchemyError

    app, client, endpoint, calls, _ = journey

    def fail_read(*args):
        raise SQLAlchemyError("PRIVATE READ DETAILS")

    with app.app_context():
        engine = db.engine
    event.listen(engine, "before_cursor_execute", fail_read)
    try:
        response = client.post(endpoint)
    finally:
        event.remove(engine, "before_cursor_execute", fail_read)
    assert response.status_code == 503
    assert b"PRIVATE READ DETAILS" not in response.data
    assert not calls


def test_duplicate_json_fields_are_rejected_as_ambiguous_output(journey, monkeypatch):
    app, client, endpoint, calls, transport = journey

    def duplicate(url, **kwargs):
        response = transport(url, **kwargs)
        raw = json.dumps(response.output).replace('"status": "supported"', '"status": "not_applicable", "status": "supported"', 1)
        response.json = lambda: {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": raw}]}}]}
        return response

    monkeypatch.setattr("requests.post", duplicate)
    assert client.post(endpoint).status_code == 422
    assert not summaries(app)
