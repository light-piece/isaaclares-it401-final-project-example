"""Coordinate exact retained evidence context, validation and atomic storage."""
import hashlib
import json
from contextlib import contextmanager
from threading import Lock
from urllib.parse import urlsplit
from uuid import uuid4

from flask import abort
from itsdangerous import BadSignature, URLSafeSerializer

from extensions import db
from models import EvidenceSummary, EvidenceSummaryAction, InvestigationBrief, InvestigationRun
from services.evidence_summary_contract import (
    CONTEXT_VERSION, FIXED_REQUEST, OUTPUT_SCHEMA, PROMPT_VERSION, SCHEMA_VERSION,
    SYSTEM_TASK, SummaryError, validate_output,
)
from services.gemini_summary import GeminiSummaryProvider

CONTEXT_FIELDS = (
    "title", "source_organization", "source_type", "published_date", "incident_date",
    "retrieved_at", "technology", "triggering_change", "impact", "cause", "lesson",
)
REQUIRED_FIELDS = ("title", "source_organization", "source_type", "published_date",
                   "retrieved_at", "triggering_change", "impact", "cause", "lesson")
CHANGE_FIELDS = ("change_ticket", "associated_change_title", "associated_change_risk_level",
                 "associated_change_review_status")

_active_runs = set()
_active_guard = Lock()


@contextmanager
def generation_slot(run_id):
    """One call per run across threads, limited to this Python process."""
    with _active_guard:
        if run_id in _active_runs:
            raise SummaryError("An Evidence Summary action is already in progress. Reload after it finishes; no extra call was made.")
        _active_runs.add(run_id)
    try:
        yield
    finally:
        with _active_guard:
            _active_runs.remove(run_id)


def action_signer(config):
    return URLSafeSerializer(config["SECRET_KEY"], salt="evidence-summary-action-v1")


def summary_actions(run_id, brief_id, browser_id, digest, latest_id, config):
    """Signed inputs constrain an action; authorization always reads the owned run."""
    return {operation: action_signer(config).dumps({
        "id": str(uuid4()), "run": run_id, "brief": brief_id, "browser": browser_id,
        "digest": digest, "latest": latest_id, "operation": operation,
    }) for operation in ("generate", "regenerate")}


def completed_brief(run_id, brief_id, browser_id):
    run = db.session.get(InvestigationRun, run_id)
    if run is None or run.browser_id != browser_id:
        abort(404)
    if run.state.get("stage") != "complete" or run.state.get("brief_id") != brief_id:
        abort(409, description="Choose the completed Investigation Brief belonging to this run.")
    brief = db.session.get(InvestigationBrief, brief_id)
    if brief is None or brief.incident_case_id != run.incident_case_id:
        abort(404)
    return run, brief


def build_context(run, brief, config):
    snapshot = run.state.get("evidence_snapshot")
    if not isinstance(snapshot, dict) or snapshot.get("source_type") != "Incident Evidence" or any(
        not isinstance(snapshot.get(field), str) or not snapshot[field].strip() for field in REQUIRED_FIELDS
    ):
        raise SummaryError("No suitable retained primary incident context is available. Start a new investigation with complete evidence.")
    supporting = run.state.get("supporting_evidence", [])
    if not isinstance(supporting, list):
        raise SummaryError("Retained supporting evidence is unavailable. Start a new investigation.")
    snapshots = [snapshot, *supporting]
    if len(snapshots) > config["SUMMARY_MAX_SOURCES"]:
        raise SummaryError("Retained context exceeds the source-count bound. Start a narrower investigation; no evidence was removed or truncated.")
    sources, mapping = {}, {}
    for index, retained in enumerate(snapshots, 1):
        if not isinstance(retained, dict) or (index > 1 and retained.get("source_type") not in ("Industry Guidance", "Research")):
            raise SummaryError("Retained supporting evidence must be Industry Guidance or Research. Start a new investigation.")
        fields = {field: retained[field] for field in CONTEXT_FIELDS if field in retained}
        if any(not isinstance(value, str) for value in fields.values()):
            raise SummaryError("Retained evidence has invalid fields. No evidence was sent.")
        # Identity belongs to this exact retained payload, even for legacy attachments
        # without database IDs. Never resolve a replacement catalog row by URL/title.
        identity = "sha256:" + hashlib.sha256(json.dumps(retained, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        fields["retained_identity"] = identity
        handle = f"S{index}"
        sources[handle] = fields
        url = retained.get("original_url", "")
        if not isinstance(url, str):
            raise SummaryError("Retained source metadata is invalid. No evidence was sent.")
        try:
            parsed = urlsplit(url)
            safe_url = url if parsed.scheme in ("http", "https") and parsed.netloc else None
        except ValueError:
            safe_url = None
        mapping[handle] = {
            "record_id": run.incident_case_id if index == 1 else retained.get("record_id"),
            "revision_id": retained.get("revision_id"), "retained_identity": identity,
            "source_type": fields.get("source_type"), "title": fields.get("title") or "Untitled retained source",
            "url": safe_url,
        }
    change = {field: getattr(brief, field) for field in CHANGE_FIELDS}
    if any(not isinstance(value, str) or not value.strip() for value in change.values()):
        raise SummaryError("The saved IT Change framing is incomplete. No evidence was sent.")
    values = [value for fields in sources.values() for value in fields.values()] + list(change.values())
    if any(len(value) > config["SUMMARY_MAX_FIELD_CHARS"] for value in values):
        raise SummaryError("Retained context exceeds a field bound. Start a narrower investigation; no evidence was removed or truncated.")
    context = {"sources": sources, "change": change}
    if len(json.dumps(context, sort_keys=True, ensure_ascii=False)) > config["SUMMARY_MAX_CONTEXT_CHARS"]:
        raise SummaryError("Retained context exceeds the total context bound. Start a narrower investigation; no evidence was removed or truncated.")
    return context, mapping


def fingerprint(context, mapping, provider):
    effective = {"context": context, "sources": mapping, "provider": "gemini", "model": provider.model,
                 "settings": provider.settings, "prompt_version": PROMPT_VERSION,
                 "schema_version": SCHEMA_VERSION, "context_version": CONTEXT_VERSION,
                 "system_task": SYSTEM_TASK, "fixed_request": FIXED_REQUEST, "schema": OUTPUT_SCHEMA}
    return hashlib.sha256(json.dumps(effective, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def saved_summaries(run_id, brief_id, digest):
    """Prefer the latest matching version; otherwise expose the latest as historical."""
    query = db.select(EvidenceSummary).filter_by(run_id=run_id, brief_id=brief_id)
    latest = db.session.scalar(query.order_by(EvidenceSummary.id.desc()))
    matching = db.session.scalar(query.filter_by(input_fingerprint=digest).order_by(EvidenceSummary.id.desc())) if digest else None
    return matching or latest, bool(matching), latest.id if latest else None


def generate_summary(run_id, brief_id, browser_id, config, token):
    with generation_slot(run_id):
        return submit_summary(run_id, brief_id, browser_id, config, token)


def submit_summary(run_id, brief_id, browser_id, config, token):
    run, brief = completed_brief(run_id, brief_id, browser_id)
    try:
        action = action_signer(config).loads(token)
    except (BadSignature, TypeError):
        raise SummaryError("This summary action is invalid. Reload the page before trying again.") from None
    if not isinstance(action, dict) or any(action.get(key) != value for key, value in (
        ("run", run_id), ("brief", brief_id), ("browser", browser_id),
    )) or action.get("operation") not in ("generate", "regenerate") or not isinstance(action.get("id"), str):
        raise SummaryError("This summary action does not belong to this investigation. Reload the page.")
    context, mapping = build_context(run, brief, config)
    provider = GeminiSummaryProvider(config)
    digest = fingerprint(context, mapping, provider)
    if action.get("digest") != digest:
        raise SummaryError("The effective summary inputs changed. Reload the page before generating; no call was made.")
    receipt = db.session.get(EvidenceSummaryAction, action["id"])
    if receipt:
        if receipt.summary_id:
            return db.session.get(EvidenceSummary, receipt.summary_id)
        raise SummaryError("This action was already submitted and no new summary was saved. Reload for a new deliberate action.")
    saved, matches, latest_id = saved_summaries(run_id, brief_id, digest)
    if action.get("latest") != latest_id:
        raise SummaryError("A newer summary was saved after this page opened. Reload it; no call was made.")
    receipt = EvidenceSummaryAction(id=action["id"], run_id=run_id)
    db.session.add(receipt)
    if matches and action["operation"] == "generate":
        receipt.summary_id = saved.id
        db.session.commit()
        return saved
    # Persist only a consumed-action receipt, then release the transaction for HTTP.
    # An interrupted/failed call remains consumed, even across a process restart.
    db.session.commit()
    db.session.rollback()
    raw = provider.generate(context)
    output = validate_output(raw, context, config["SUMMARY_MAX_OUTPUT_CHARS"])
    db.session.rollback()
    run, brief = completed_brief(run_id, brief_id, browser_id)
    current_context, current_mapping = build_context(run, brief, config)
    _, _, current_latest = saved_summaries(run_id, brief_id, digest)
    if fingerprint(current_context, current_mapping, GeminiSummaryProvider(config)) != digest or current_latest != latest_id:
        raise SummaryError("The investigation, generation settings or saved summary changed during generation. No new summary was saved. Reload before trying again.")
    saved = EvidenceSummary(run_id=run_id, brief_id=brief_id, output=output, context=context,
        source_mapping=mapping, fixed_request=FIXED_REQUEST, provider="gemini", model=provider.model,
        prompt_version=PROMPT_VERSION, schema_version=SCHEMA_VERSION, context_version=CONTEXT_VERSION,
        settings=provider.settings, input_fingerprint=digest)
    db.session.add(saved)
    db.session.flush()
    receipt = db.session.get(EvidenceSummaryAction, action["id"])
    receipt.summary_id = saved.id
    db.session.commit()
    return saved
