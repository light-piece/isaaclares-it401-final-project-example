"""Coordinate exact retained evidence context, validation and atomic storage."""
import hashlib
import json
from urllib.parse import urlsplit

from flask import abort

from extensions import db
from models import EvidenceSummary, InvestigationBrief, InvestigationRun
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


def generate_summary(run_id, brief_id, browser_id, config):
    run, brief = completed_brief(run_id, brief_id, browser_id)
    context, mapping = build_context(run, brief, config)
    provider = GeminiSummaryProvider(config)
    digest = fingerprint(context, mapping, provider)
    # Copy bounded values and release the read transaction during the network call.
    db.session.rollback()
    raw = provider.generate(context)
    output = validate_output(raw, context, config["SUMMARY_MAX_OUTPUT_CHARS"])
    run, brief = completed_brief(run_id, brief_id, browser_id)
    current_context, current_mapping = build_context(run, brief, config)
    if fingerprint(current_context, current_mapping, provider) != digest:
        raise SummaryError("The retained investigation changed during generation. Reload it before trying again.")
    saved = EvidenceSummary(run_id=run_id, brief_id=brief_id, output=output, context=context,
        source_mapping=mapping, fixed_request=FIXED_REQUEST, provider="gemini", model=provider.model,
        prompt_version=PROMPT_VERSION, schema_version=SCHEMA_VERSION, context_version=CONTEXT_VERSION,
        settings=provider.settings, input_fingerprint=digest)
    db.session.add(saved)
    db.session.commit()
    return saved
