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


def complete_with_sources(journey, source_types):
    from models import IncidentCase

    app, client, _, _, _ = journey
    client.get('/investigations/search')
    case_url = client.post('/investigations').headers['Location']
    with app.app_context():
        run_id = db.session.scalar(db.select(InvestigationRun).order_by(InvestigationRun.updated_at.desc())).id
        ids = [db.session.scalar(db.select(IncidentCase.id).filter_by(source_type=kind)) for kind in source_types]
    for source_id in ids:
        assert client.post(f'/investigations/history/{run_id}/evidence', data={'case_id': source_id}).status_code == 303
    for action in ('discover', 'inspect', 'explain', 'finding', 'control', 'brief'):
        assert client.post(case_url, data={'action': action, 'lead_strength': 'credible', 'change_ticket': 'CHG-1051'}).status_code == 303
    with app.app_context():
        run = db.session.get(InvestigationRun, run_id)
        return f'/investigations/history/{run_id}/briefs/{run.state["brief_id"]}/summary'


def test_retained_guidance_comparison_is_cited_and_reopened(journey, monkeypatch):
    app, client, _, calls, transport = journey
    endpoint = complete_with_sources(journey, ['Industry Guidance'])

    def compare(url, **kwargs):
        response = transport(url, **kwargs)
        context = json.loads(kwargs['json']['contents'][0]['parts'][1]['text'])
        assert context['sources']['S2']['source_type'] == 'Industry Guidance'
        citations = [{'source': handle, 'field': 'lesson', 'excerpt': context['sources'][handle]['lesson']}
                     for handle in ('S1', 'S2')]
        response.output['supporting_guidance'] = {
            'status': 'supported', 'limitations': 'This relationship does not establish local applicability.',
            'claims': [{'text': 'The incident lesson concerns traffic capacity and recovery behavior; the guidance concerns assigning recovery work. Together they leave local capacity and service-specific responsibility unestablished.',
                        'citations': citations}]}
        return response

    monkeypatch.setattr('requests.post', compare)
    assert client.post(endpoint).status_code == 303
    response = client.get(endpoint)
    assert b'The incident lesson concerns traffic capacity' in response.data
    assert b'S2' in response.data
    saved = summaries(app)[0]
    assert saved.source_mapping['S2']['source_type'] == 'Industry Guidance'
    assert saved.source_mapping['S2']['retained_identity']
    assert len(calls) == 1


@pytest.mark.parametrize('problem', ['guidance_only', 'incident_only', 'invented', 'mismatch', 'metadata'])
def test_comparison_requires_relevant_retained_source_references(journey, monkeypatch, problem):
    app, client, _, _, transport = journey
    endpoint = complete_with_sources(journey, ['Industry Guidance'])

    def invalid_comparison(url, **kwargs):
        response = transport(url, **kwargs)
        context = json.loads(kwargs['json']['contents'][0]['parts'][1]['text'])
        citations = [{'source': handle, 'field': 'lesson', 'excerpt': context['sources'][handle]['lesson']}
                     for handle in ('S1', 'S2')]
        if problem == 'guidance_only':
            citations.pop(0)
        elif problem == 'incident_only':
            citations.pop()
        elif problem == 'invented':
            citations[1]['source'] = 'S999'
        elif problem == 'mismatch':
            citations[1]['excerpt'] = context['sources']['S1']['lesson']
        else:
            citations[1].update(field='title', excerpt=context['sources']['S2']['title'])
        response.output['scope_differences'] = {'status': 'supported', 'limitations': 'Local applicability unknown.',
            'claims': [{'text': 'The sources have different scopes.', 'citations': citations}]}
        return response

    monkeypatch.setattr('requests.post', invalid_comparison)
    assert client.post(endpoint).status_code == 422
    assert not summaries(app)


@pytest.mark.parametrize('bound', ['source', 'field', 'aggregate'])
def test_bounds_cover_selected_guidance_without_mutating_investigation(journey, bound):
    app, client, _, calls, _ = journey
    endpoint = complete_with_sources(journey, ['Industry Guidance'])
    with app.app_context():
        run = db.session.get(InvestigationRun, endpoint.split('/')[3])
        before = json.dumps(run.state, sort_keys=True)
        if bound == 'source':
            app.config['SUMMARY_MAX_SOURCES'] = 1
        elif bound == 'field':
            # The primary source fits; only the supporting field is oversized.
            supporting = [dict(item) for item in run.state['supporting_evidence']]
            supporting[0]['lesson'] = 'x' * 4001
            run.state = {**run.state, 'supporting_evidence': supporting}
            db.session.commit()
            before = json.dumps(run.state, sort_keys=True)
        else:
            app.config['SUMMARY_MAX_CONTEXT_CHARS'] = 2200
    response = client.post(endpoint)
    assert response.status_code == 422
    assert b'Start a narrower investigation' in response.data
    assert not calls and not summaries(app)
    with app.app_context():
        assert json.dumps(db.session.get(InvestigationRun, endpoint.split('/')[3]).state, sort_keys=True) == before


def test_sparse_unrelated_and_research_snapshots_preserve_unknowns_and_identity(journey, monkeypatch):
    app, client, _, calls, transport = journey
    endpoint = complete_with_sources(journey, ['Industry Guidance'])
    with app.app_context():
        run = db.session.get(InvestigationRun, endpoint.split('/')[3])
        guidance = dict(run.state['supporting_evidence'][0])
        guidance.pop('revision_id', None)
        guidance.pop('cause', None)
        guidance['explanation'] = 'EXCLUDED ANALOGY'
        guidance['risk_finding'] = 'EXCLUDED FINDING'
        research = {**guidance, 'source_type': 'Research', 'title': 'Retained limited-scope study',
                    'lesson': 'Only the studied service was evaluated.'}
        run.state = {**run.state, 'supporting_evidence': [guidance, research]}
        db.session.commit()

    def unknowns(url, **kwargs):
        response = transport(url, **kwargs)
        context = json.loads(kwargs['json']['contents'][0]['parts'][1]['text'])
        assert 'cause' not in context['sources']['S2']
        assert context['sources']['S3']['source_type'] == 'Research'
        response.output['supporting_guidance']['limitations'] = 'No direct relationship is established by the selected evidence.'
        response.output['scope_differences']['limitations'] = 'The study cannot establish local applicability.'
        response.output['evidence_gaps']['limitations'] = 'Missing control documentation does not establish that a control was absent.'
        return response

    monkeypatch.setattr('requests.post', unknowns)
    assert client.post(endpoint).status_code == 303
    saved = summaries(app)[0]
    assert saved.source_mapping['S2']['record_id'] is None
    assert saved.source_mapping['S2']['revision_id'] is None
    assert saved.source_mapping['S2']['retained_identity'] != saved.source_mapping['S3']['retained_identity']
    assert 'EXCLUDED' not in json.dumps(calls)
    # A later mutable catalog revision cannot replace either retained snapshot.
    from models import IncidentCase
    with app.app_context():
        row = db.session.scalar(db.select(IncidentCase).filter_by(source_type='Industry Guidance'))
        row.title = 'MUTABLE REPLACEMENT'
        row.lesson = 'MUTABLE REPLACEMENT'
        db.session.commit()
    app.config['GEMINI_API_KEY'] = None
    reopened = client.get(endpoint)
    assert b'Missing control documentation does not establish' in reopened.data
    assert b'Retained limited-scope study' in reopened.data
    assert b'MUTABLE REPLACEMENT' not in reopened.data
    assert len(calls) == 1


def test_contradictory_guidance_can_be_bounded_without_forcing_a_finding(journey, monkeypatch):
    app, client, _, _, transport = journey
    endpoint = complete_with_sources(journey, ['Industry Guidance'])
    with app.app_context():
        run = db.session.get(InvestigationRun, endpoint.split('/')[3])
        supporting = [dict(item) for item in run.state['supporting_evidence']]
        supporting[0]['lesson'] = 'This retained guidance limits its recommendation to a different service.'
        run.state = {**run.state, 'supporting_evidence': supporting}
        db.session.commit()

    def bounded(url, **kwargs):
        response = transport(url, **kwargs)
        context = json.loads(kwargs['json']['contents'][0]['parts'][1]['text'])
        response.output['scope_differences'] = {
            'status': 'supported', 'limitations': 'The retained evidence cannot resolve applicability to this IT Change.',
            'claims': [{'text': 'The guidance limits its recommendation to a different service, so it cannot establish the incident lesson applies locally.',
                'citations': [{'source': 'S1', 'field': 'lesson', 'excerpt': context['sources']['S1']['lesson']},
                              {'source': 'S2', 'field': 'lesson', 'excerpt': context['sources']['S2']['lesson']}]}]}
        return response

    monkeypatch.setattr('requests.post', bounded)
    assert client.post(endpoint).status_code == 303
    response = client.get(endpoint)
    assert b'cannot resolve applicability' in response.data
    assert b'href="#source-S2"' in response.data
