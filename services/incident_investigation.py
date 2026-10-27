"""Stored incident retrieval, source import, and investigation guidance."""
from dataclasses import dataclass
from datetime import datetime, timezone
import re

from extensions import db
from models import IncidentCase, SearchTelemetry
from services.evidence_library import SOURCE_FIELDS, correct_legacy_aws_attribution, pending_revision, publish_revision, store_pending
from services.evidence_catalog import AWS_NETWORK_CASE as NETWORK_CATALOG_RECORD
from services.stored_search import retrieve_records

PAGE_SIZE = 10
MAX_QUERY_LENGTH = 200
SORT_OPTIONS = ("relevance", "newest", "oldest", "title")
SOURCE_OPTIONS = ("AWS", "Cloudflare", "IBM", "Splunk")
SOURCE_TYPE_OPTIONS = ("Incident Evidence", "Industry Guidance", "Research")
TYPE_OPTIONS = ("Network", "DNS", "Deployment", "Access", "Configuration", "Capacity")

AWS_NETWORK_CASE = {field: NETWORK_CATALOG_RECORD[field] for field in SOURCE_FIELDS} | {
    "reviewed": False, "review_status": "pending-review",
}


class IncidentImportError(ValueError):
    """A source could not be converted into a safe normalized Incident Case."""


class AwsIncidentSourceAdapter:
    """Deterministic adapter for the curated AWS public incident snapshot."""

    source_key = "AWS"

    def acquire(self):
        return {**NETWORK_CATALOG_RECORD, "retrieved_at": datetime.now(timezone.utc)}


def normalize_import_record(record):
    required = (
        "source_organization", "source_type", "title", "published_date", "original_url",
        "incident_type", "technology", "triggering_change", "impact", "cause",
        "lesson", "searchable_text", "availability",
    )
    if not isinstance(record, dict):
        raise IncidentImportError("The source returned content in an unsupported format.")
    missing = [field for field in required if not str(record.get(field, "")).strip()]
    if missing:
        raise IncidentImportError(f"The source snapshot is missing required fields: {', '.join(missing)}.")
    if not str(record["original_url"]).startswith(("https://", "http://")):
        raise IncidentImportError("The source snapshot does not contain a valid original URL.")
    return {field: record[field] for field in required} | {
        **{field: record[field] for field in ("key", "source_title", "incident_date", "verified_at", "verification_type", "document_format", "explanation", "risk_finding", "preventative_control", "missing_control", "next_checks") if field in record},
        "retrieved_at": record.get("retrieved_at") or datetime.now(timezone.utc),
        "reviewed": False,
        "review_status": "pending-review",
        "source_error": None,
    }


def normalize_query(value):
    return " ".join(value.split()).casefold()


def pawcket(stage, weak=False, snapshot=None):
    if weak:
        return "That is a lead, not proof. A keyword coincidence is not a Risk Finding—suspicious infrastructure has fooled better diagrams."
    messages = {
        "briefing": "Start with the path the traffic took. Networks do not become safer just because someone called one path redundant.",
        "lead": "The source supports a capacity lesson, not a claim about your local Affected System. Keep that distinction intact.",
        "explanation": "Plain version: the spare bridge was too small for everyone sent across it. Test the backup path before the main path goes away.",
        "finding": "Good. State what the evidence supports and what it does not; certainty cosplay is not a control.",
        "control": "A staged shift, capacity validation, and rollback threshold make a far less exciting outage story.",
    }
    if snapshot:
        if stage == "explanation":
            return snapshot.get("explanation", snapshot["lesson"])
        if stage == "control":
            return snapshot.get("preventative_control", snapshot["lesson"])
        if stage == "lead":
            return "Read what this source actually establishes: " + snapshot["cause"]
        if stage == "briefing" and snapshot.get("key") != "aws-ebs-2011":
            return "Follow the triggering change and its dependencies. " + snapshot["lesson"]
    return messages[stage]


@dataclass(frozen=True)
class SearchPage:
    results: list
    total: int
    page: int
    pages: int
    normalized_query: str
    page_size: int = PAGE_SIZE


@dataclass(frozen=True)
class SearchResult:
    record: object
    record_type: str
    match_reason: str


class IncidentInvestigationService:
    def __init__(self, source_adapter=None):
        self.source_adapter = source_adapter or AwsIncidentSourceAdapter()

    def import_aws_case(self):
        correct_legacy_aws_attribution()
        try:
            record = normalize_import_record(self.source_adapter.acquire())
        except IncidentImportError:
            raise
        except Exception as exc:
            raise IncidentImportError("The AWS source is unavailable. The stored investigation data was not changed.") from exc
        try:
            case = store_pending(record)
        except Exception as exc:
            db.session.rollback()
            raise IncidentImportError("The imported source could not be saved. The previous snapshot is still available.") from exc
        return case

    def ensure_aws_case(self):
        """Open the established demo path with the curated case already accepted."""
        correct_legacy_aws_attribution()
        case = db.session.scalar(db.select(IncidentCase).filter_by(original_url=AWS_NETWORK_CASE["original_url"]))
        if case is None:
            case = IncidentCase(**{**AWS_NETWORK_CASE, "reviewed": True, "review_status": "accepted"})
            db.session.add(case)
        elif not case.reviewed or case.review_status != "accepted":
            raise ValueError("The featured source is awaiting review or was rejected. Choose another reviewed Incident Case.")
        db.session.commit()
        return case

    def review_case(self, case, decision, revision=None):
        if decision not in {"accept", "reject"}:
            raise ValueError("Choose whether to accept or reject the imported source.")
        try:
            publish_revision(case, revision or pending_revision(case), decision)
        except Exception as exc:
            db.session.rollback()
            raise IncidentImportError("The source review could not be saved. Please try again.") from exc
        return case

    def search(self, original_query, source="", incident_type="", technology="", sort="relevance", page=1, *, source_type=""):
        normalized = normalize_query(original_query)
        if len(normalized) > MAX_QUERY_LENGTH:
            raise ValueError(f"That search query is too long; use {MAX_QUERY_LENGTH} characters or fewer.")
        if source and source not in SOURCE_OPTIONS:
            raise ValueError("Unknown source organization filter.")
        if source_type and source_type not in SOURCE_TYPE_OPTIONS:
            raise ValueError("Unknown source type filter.")
        if incident_type and incident_type not in TYPE_OPTIONS:
            raise ValueError("Unknown incident type filter.")
        if sort not in SORT_OPTIONS:
            raise ValueError("Unknown sort option.")
        if len(technology) > MAX_QUERY_LENGTH:
            raise ValueError("Use 200 characters or fewer for the technology filter.")
        if page < 1:
            raise ValueError("Page must be a positive number.")
        rows, total, pages = retrieve_records(normalized, source=source, source_type=source_type,
            incident_type=incident_type, technology=technology, sort=sort, page=page, page_size=PAGE_SIZE)
        results = []
        for record, kind in rows:
            if kind == "review":
                results.append(SearchResult(record, "Change-Risk Review", self.review_match_reason(record, normalized)))
            else:
                record_type = "Incident Case" if record.source_type == "Incident Evidence" else record.source_type
                results.append(SearchResult(record, record_type, self.match_reason(record, normalized)))
        return SearchPage(results, total, page, pages, normalized)

    def match_reason(self, case, normalized):
        if not normalized:
            return "Reviewed record in the selected library filters"
        if normalized and normalized == case.title.casefold(): return "Exact Incident Case title match"
        if any(term in case.title.casefold() for term in normalized.split()): return "Incident Case title match"
        if any(term in case.technology.casefold() for term in normalized.split()): return "Affected technology match"
        if any(term in case.incident_type.casefold() for term in normalized.split()): return "Incident type match"
        return "Source evidence text match"

    @staticmethod
    def review_match_reason(review, normalized):
        if normalized and normalized == review.title.casefold():
            return "Exact Change-Risk Review title match"
        if any(term in review.title.casefold() for term in normalized.split()):
            return "Change-Risk Review title match"
        return "Change-Risk Review description match"

    def record_search(self, original_query, page, result_count, *, source="", source_type="", incident_type="", technology="", sort="relevance", selected_case_id=None, selected_rank=None, event_type="search"):
        try:
            db.session.add(SearchTelemetry(original_query=original_query, normalized_query=normalize_query(original_query), filters={"source": source, "source_type": source_type, "incident_type": incident_type, "technology": technology}, sort=sort, page=page, result_count=result_count, no_results=not bool(result_count), selected_case_id=selected_case_id, selected_rank=selected_rank, event_type=event_type))
            db.session.commit()
            return True
        except Exception:
            db.session.rollback()
            return False

    def record_activity(self, case_id, event_type):
        return self.record_search("", 1, 0, selected_case_id=case_id, sort="relevance", event_type=event_type)
