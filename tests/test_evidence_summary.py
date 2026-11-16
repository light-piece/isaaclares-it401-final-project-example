import json
import re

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
            "overview": {"text": "The retained incident links a network failure to its reported cause.",
                "citations": [{"source": "S1", "field": "cause", "excerpt": cause}]},
            "key_takeaways": [{"concept": "incident_mechanism", "text": "The retained incident describes a network failure.",
                "citations": [{"source": "S1", "field": "cause", "excerpt": cause}]}],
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


def action_token(client, endpoint, regenerate=False):
    page = client.get(endpoint)
    tokens = re.findall(rb'name="summary_action" value="([^"]+)"', page.data)
    return tokens[1 if regenerate else 0].decode() if tokens else "invalid"


def submit(client, endpoint, regenerate=False, **kwargs):
    return client.post(endpoint, data={"summary_action": action_token(client, endpoint, regenerate)}, **kwargs)


def test_generate_persists_provenance_and_reopens_without_provider(journey):
    from models import EvidenceSummary

    app, client, endpoint, calls, _ = journey
    response = submit(client, endpoint, follow_redirects=True)
    assert response.status_code == 200
    assert b"AI-generated Evidence Summary" in response.data
    assert b"retained curated evidence, not publisher quotations" in response.data
    assert b"<h3>Overview</h3>" in response.data
    assert b"<h3>Key takeaways</h3>" in response.data
    assert b'<details class="summary-excerpt">' in response.data
    assert b'<details class="summary-evidence-detail">' in response.data
    assert b"No guidance transmitted" in response.data
    response_schema = calls[0]["generationConfig"]["responseJsonSchema"]["properties"]
    assert response_schema["key_takeaways"]["type"] == "array"
    assert "maxItems" not in response_schema["key_takeaways"]
    citations_schema = response_schema["overview"]["properties"]["citations"]
    assert citations_schema["type"] == "array"
    assert "minItems" not in citations_schema and "maxItems" not in citations_schema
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


@pytest.mark.parametrize("problem", ["json", "blank", "extra", "missing", "type", "status", "length", "source", "field", "excerpt", "unsupported_guidance", "too_many_takeaways", "overview_excerpt", "overview_source", "empty_takeaway_citations", "empty_limitation"])
def test_invalid_output_is_rejected_without_success_or_storage(journey, monkeypatch, problem):
    app, client, endpoint, calls, transport = journey

    def invalid(url, **kwargs):
        response = transport(url, **kwargs)
        section = response.output["incident_mechanism"]
        if problem == "json":
            response.json = lambda: {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": "not JSON"}]}}]}
        elif problem == "empty_limitation":
            response.output["evidence_gaps"]["limitations"] = " "
        elif problem == "too_many_takeaways":
            response.output["key_takeaways"] *= 4
        elif problem == "overview_excerpt":
            response.output["overview"]["citations"][0]["excerpt"] = "invented-reference-or-excerpt"
        elif problem == "overview_source":
            response.output["overview"]["citations"][0]["source"] = "S999"
        elif problem == "empty_takeaway_citations":
            response.output["key_takeaways"].append({"concept": "evidence_gaps", "text": "The sources leave a material uncertainty.", "citations": []})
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
    response = submit(client, endpoint)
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
    response = submit(client, endpoint)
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
    assert submit(client, endpoint).status_code == 422
    assert not calls and not summaries(app)


def test_browser_isolation_and_run_brief_binding_prevent_calls(journey):
    app, client, endpoint, calls, _ = journey
    stranger = app.test_client()
    assert submit(stranger, endpoint).status_code == 404
    assert stranger.get(endpoint).status_code == 404
    assert submit(client, endpoint.replace("/briefs/1/", "/briefs/999/")).status_code == 409
    with app.app_context():
        run = db.session.scalar(db.select(InvestigationRun))
        run.state = {**run.state, "stage": "brief-ready"}
        db.session.commit()
    assert submit(client, endpoint).status_code == 409
    assert not calls


def test_saved_output_is_browser_owned_and_escaped(journey, monkeypatch):
    app, client, endpoint, calls, transport = journey

    def script_output(url, **kwargs):
        response = transport(url, **kwargs)
        response.output["incident_mechanism"]["claims"][0]["text"] = '<script>alert("untrusted")</script>'
        return response

    monkeypatch.setattr("requests.post", script_output)
    response = submit(client, endpoint, follow_redirects=True)
    assert response.status_code == 200
    assert b"&lt;script&gt;" in response.data
    assert b'<script>alert("untrusted")</script>' not in response.data
    assert app.test_client().get(endpoint).status_code == 404
    assert submit(app.test_client(), endpoint).status_code == 404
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
    assert submit(client, endpoint).status_code == 303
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
    assert submit(client, endpoint).status_code == 303

    def fail_write(*args):
        raise SQLAlchemyError("PRIVATE DATABASE DETAILS")

    event.listen(EvidenceSummary, "before_insert", fail_write)
    try:
        response = submit(client, endpoint, regenerate=True)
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
        response = submit(client, endpoint)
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
    assert submit(client, endpoint).status_code == 422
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
    assert submit(client, endpoint).status_code == 303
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
    assert submit(client, endpoint).status_code == 422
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
    response = submit(client, endpoint)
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
    assert submit(client, endpoint).status_code == 303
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
    assert submit(client, endpoint).status_code == 303
    response = client.get(endpoint)
    assert b'cannot resolve applicability' in response.data
    assert b'href="#source-S2"' in response.data


@pytest.mark.parametrize('availability', ['available', 'missing_key', 'unavailable'])
def test_generate_reuses_matching_saved_version_without_a_call(journey, monkeypatch, availability):
    app, client, endpoint, calls, _ = journey
    assert submit(client, endpoint).status_code == 303
    before = summaries(app)[0]
    if availability == 'missing_key':
        app.config['GEMINI_API_KEY'] = None
    if availability == 'unavailable':
        monkeypatch.setattr('requests.post', lambda *args, **kwargs: pytest.fail('reuse called provider'))
    response = submit(client, endpoint, follow_redirects=True)
    assert response.status_code == 200
    assert b'matches the current effective inputs' in response.data
    assert b'Generate will reuse it without calling Gemini' in response.data
    after = summaries(app)
    assert len(calls) == len(after) == 1
    assert (after[0].output, after[0].context, after[0].source_mapping, after[0].created_at) == (
        before.output, before.context, before.source_mapping, before.created_at)


def test_deliberate_regeneration_is_immutable_and_one_action_is_idempotent(journey):
    app, client, endpoint, calls, _ = journey
    initial_token = action_token(client, endpoint)
    assert client.post(endpoint, data={'summary_action': initial_token}).status_code == 303
    first = summaries(app)[0]
    token = action_token(client, endpoint, regenerate=True)
    for _ in range(2):
        assert client.post(endpoint, data={'summary_action': token}).status_code == 303
    rows = summaries(app)
    assert len(calls) == len(rows) == 2
    assert rows[0].id == first.id and rows[0].output == first.output
    assert rows[0].context == first.context and rows[0].source_mapping == first.source_mapping
    assert rows[0].input_fingerprint == rows[1].input_fingerprint
    assert rows[1].created_at >= rows[0].created_at
    assert submit(client, endpoint, regenerate=True).status_code == 303
    assert len(calls) == len(summaries(app)) == 3
    # Replaying an older successful action must display the latest appropriate row.
    assert client.post(endpoint, data={'summary_action': initial_token}, follow_redirects=True).status_code == 200
    assert len(calls) == 3
    with app.app_context():
        from models import EvidenceSummaryAction
        receipts = db.session.scalars(db.select(EvidenceSummaryAction)).all()
        assert sorted(row.summary_id for row in receipts) == [row.id for row in summaries(app)]


@pytest.mark.parametrize('failure', ['quota', 'timeout', 'invalid', 'provider', 'unexpected', 'persistence', 'missing_key'])
def test_failed_regeneration_preserves_provenance_and_consumes_action(journey, monkeypatch, failure):
    import requests
    from sqlalchemy import event
    from sqlalchemy.exc import SQLAlchemyError
    from models import EvidenceSummary

    app, client, endpoint, calls, transport = journey
    assert submit(client, endpoint).status_code == 303
    before = summaries(app)[0]
    attempted = []

    def fail(url, **kwargs):
        attempted.append(True)
        if failure == 'timeout':
            raise requests.Timeout('PRIVATE')
        if failure == 'unexpected':
            raise RuntimeError('PRIVATE')
        response = transport(url, **kwargs)
        if failure == 'invalid':
            response.output['incident_mechanism']['claims'][0]['citations'][0]['excerpt'] = 'fabricated'
        if failure in ('quota', 'provider'):
            response.status_code = 429 if failure == 'quota' else 503
        return response

    def fail_write(*args):
        raise SQLAlchemyError('PRIVATE')

    monkeypatch.setattr('requests.post', fail)
    if failure == 'missing_key':
        app.config['GEMINI_API_KEY'] = None
    token = action_token(client, endpoint, regenerate=True)
    if failure == 'persistence':
        event.listen(EvidenceSummary, 'before_insert', fail_write)
    try:
        response = client.post(endpoint, data={'summary_action': token})
    finally:
        if failure == 'persistence':
            event.remove(EvidenceSummary, 'before_insert', fail_write)
    assert response.status_code in (422, 503)
    assert b'role="alert"' in response.data
    assert b'PRIVATE' not in response.data
    assert b'AI-generated Evidence Summary' in response.data
    assert b'matches the current effective inputs' in response.data
    after = summaries(app)
    assert len(after) == 1
    for field in ('output', 'context', 'source_mapping', 'input_fingerprint', 'settings', 'created_at'):
        assert getattr(after[0], field) == getattr(before, field)
    assert len(attempted) == (0 if failure == 'missing_key' else 1)
    # A failed-save output is not cached, and replaying this same action never retries.
    replay = client.post(endpoint, data={'summary_action': token})
    assert replay.status_code == 422 and b'already submitted' in replay.data
    assert len(attempted) == (0 if failure == 'missing_key' else 1)
    monkeypatch.setattr('requests.post', transport)
    app.config['GEMINI_API_KEY'] = 'controlled-test-key'
    assert submit(client, endpoint, regenerate=True).status_code == 303
    assert len(summaries(app)) == 2


@pytest.mark.parametrize('changed', ['prompt', 'schema', 'context_version', 'request', 'model', 'settings', 'evidence', 'framing'])
def test_changed_effective_inputs_miss_and_old_inputs_can_be_reused(journey, monkeypatch, changed):
    from models import InvestigationBrief
    import services.evidence_summary as service

    app, client, endpoint, calls, _ = journey
    assert submit(client, endpoint).status_code == 303
    first = summaries(app)[0]
    old_action = action_token(client, endpoint, regenerate=True)
    restore = None
    if changed in ('prompt', 'schema', 'context_version', 'request'):
        field = {'prompt': 'PROMPT_VERSION', 'schema': 'SCHEMA_VERSION', 'context_version': 'CONTEXT_VERSION', 'request': 'FIXED_REQUEST'}[changed]
        old_value = getattr(service, field)
        monkeypatch.setattr(service, field, old_value + '-changed')
        restore = lambda: monkeypatch.setattr(service, field, old_value)
    elif changed in ('model', 'settings'):
        field = 'GEMINI_MODEL' if changed == 'model' else 'SUMMARY_MAX_OUTPUT_TOKENS'
        old_value = app.config[field]
        app.config[field] = 'another-model' if changed == 'model' else 1234
        restore = lambda: app.config.update({field: old_value})
    else:
        with app.app_context():
            run = db.session.get(InvestigationRun, endpoint.split('/')[3])
            if changed == 'evidence':
                run.state = {**run.state, 'evidence_snapshot': {**run.state['evidence_snapshot'], 'cause': 'A changed retained cause.'}}
            else:
                db.session.get(InvestigationBrief, run.state['brief_id']).associated_change_title = 'Changed saved framing'
            db.session.commit()
    page = client.get(endpoint)
    assert b'Historical saved summary' in page.data
    assert client.post(endpoint, data={'summary_action': old_action}).status_code == 422
    assert len(calls) == 1
    assert submit(client, endpoint).status_code == 303
    rows = summaries(app)
    assert len(rows) == len(calls) == 2
    assert rows[0].input_fingerprint != rows[1].input_fingerprint
    assert rows[0].context == first.context and rows[0].source_mapping == first.source_mapping
    if restore:
        restore()
        page = client.get(endpoint)
        assert b'matches the current effective inputs' in page.data
        assert rows[0].model.encode() in page.data
        assert submit(client, endpoint).status_code == 303
        assert len(calls) == len(summaries(app)) == 2


def test_reuse_is_scoped_to_owned_run_and_signed_actions(journey):
    app, client, endpoint, calls, _ = journey
    assert submit(client, endpoint).status_code == 303
    token = action_token(client, endpoint, regenerate=True)
    second_endpoint = complete_with_sources(journey, [])
    assert second_endpoint != endpoint
    assert client.post(second_endpoint, data={'summary_action': token}).status_code == 422
    assert submit(client, second_endpoint).status_code == 303
    stranger = app.test_client()
    assert stranger.post(endpoint, data={'summary_action': token}).status_code == 404
    stranger_endpoint = complete_with_sources((app, stranger, endpoint, calls, None), [])
    assert submit(stranger, stranger_endpoint).status_code == 303
    rows = summaries(app)
    assert len(calls) == len(rows) == 3
    assert len({row.run_id for row in rows}) == 3
    assert len({row.input_fingerprint for row in rows}) == 1
    with app.app_context():
        assert len({db.session.get(InvestigationRun, row.run_id).incident_case_id for row in rows}) == 1
    assert client.post(endpoint, data={'summary_action': token + 'tampered'}).status_code == 422
    assert client.post(endpoint, data={'input_fingerprint': rows[0].input_fingerprint, 'source': 'client evidence'}).status_code == 422
    assert len(calls) == 3


@pytest.mark.parametrize('change', ['evidence', 'framing', 'model', 'prompt', 'owner', 'stage', 'brief', 'newer'])
def test_stale_completion_cannot_save_or_replace_newer_work(journey, monkeypatch, change):
    from models import EvidenceSummary, InvestigationBrief
    import services.evidence_summary as service

    app, client, endpoint, calls, transport = journey
    assert submit(client, endpoint).status_code == 303
    first = summaries(app)[0]
    run_id = endpoint.split('/')[3]
    expected_count = 1

    def mutate_while_in_flight(url, **kwargs):
        nonlocal expected_count
        # The real transport boundary must have no open database transaction.
        assert not db.session().in_transaction()
        response = transport(url, **kwargs)
        if change == 'model':
            app.config['GEMINI_MODEL'] = 'changed-during-generation'
        elif change == 'prompt':
            monkeypatch.setattr(service, 'PROMPT_VERSION', 'changed-during-generation')
        else:
            with app.app_context():
                run = db.session.get(InvestigationRun, run_id)
                if change == 'evidence':
                    run.state = {**run.state, 'evidence_snapshot': {**run.state['evidence_snapshot'], 'cause': 'Changed in flight'}}
                elif change == 'framing':
                    db.session.get(InvestigationBrief, run.state['brief_id']).change_ticket = 'CHG-CHANGED'
                elif change == 'owner':
                    run.browser_id = 'another-browser'
                elif change in ('stage', 'brief'):
                    run.state = {**run.state, **({'stage': 'brief-ready'} if change == 'stage' else {'brief_id': 999})}
                else:
                    values = {column.name: getattr(first, column.name) for column in EvidenceSummary.__table__.columns
                              if column.name not in ('id', 'created_at')}
                    values['output'] = json.loads(json.dumps(first.output))
                    values['output']['incident_mechanism']['limitations'] = 'Newer independently saved version.'
                    db.session.add(EvidenceSummary(**values))
                    expected_count = 2
                db.session.commit()
        return response

    monkeypatch.setattr('requests.post', mutate_while_in_flight)
    response = submit(client, endpoint, regenerate=True)
    assert response.status_code == (404 if change == 'owner' else 409 if change in ('stage', 'brief') else 422)
    rows = summaries(app)
    assert len(rows) == expected_count and len(calls) == 2
    assert rows[0].output == first.output and rows[0].input_fingerprint == first.input_fingerprint
    if change == 'newer':
        assert b'Newer independently saved version' in response.data
    elif change in ('evidence', 'framing', 'model', 'prompt'):
        assert b'Historical saved summary' in response.data
        assert b'No new summary was saved' in response.data


def test_overlapping_actions_make_only_one_call_and_stale_page_cannot_regenerate(journey, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor

    app, client, endpoint, calls, transport = journey
    assert submit(client, endpoint).status_code == 303
    first_token = action_token(client, endpoint, regenerate=True)
    second_token = action_token(client, endpoint, regenerate=True)
    sibling = app.test_client()
    with client.session_transaction() as owner_session:
        owner_values = dict(owner_session)
    with sibling.session_transaction() as sibling_session:
        sibling_session.update(owner_values)
    overlaps = []

    def overlapping(url, **kwargs):
        with ThreadPoolExecutor(max_workers=1) as executor:
            response = executor.submit(sibling.post, endpoint, data={'summary_action': second_token}).result(timeout=5)
        overlaps.append(response)
        return transport(url, **kwargs)

    monkeypatch.setattr('requests.post', overlapping)
    assert client.post(endpoint, data={'summary_action': first_token}).status_code == 303
    assert len(overlaps) == 1 and overlaps[0].status_code == 422
    assert b'already in progress' in overlaps[0].data
    assert len(calls) == len(summaries(app)) == 2
    # The other tab's unused token is now stale, rather than an accidental new version.
    response = sibling.post(endpoint, data={'summary_action': second_token})
    assert response.status_code == 422 and b'newer summary was saved' in response.data
    assert len(calls) == 2
    monkeypatch.setattr('requests.post', transport)
    assert submit(client, endpoint, regenerate=True).status_code == 303
    assert len(calls) == len(summaries(app)) == 3
