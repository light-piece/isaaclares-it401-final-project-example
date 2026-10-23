"""Stored incident retrieval, source import, and investigation guidance."""
from dataclasses import dataclass
from datetime import datetime, timezone
import re

from sqlalchemy import case, func, literal, or_

from extensions import db
from models import ChangeRiskReview, IncidentCase, SearchTelemetry

PAGE_SIZE = 10
SORT_OPTIONS = ("relevance", "newest", "oldest", "title")
SOURCE_OPTIONS = ("AWS", "Cloudflare", "IBM", "Splunk")
TYPE_OPTIONS = ("Network", "DNS", "Deployment", "Access", "Configuration", "Capacity")

AWS_NETWORK_CASE = {
    "source_organization": "AWS",
    "source_type": "Incident Evidence",
    "title": "AWS network traffic shift isolated storage nodes",
    "published_date": "2017-03-01",
    "original_url": "https://aws.amazon.com/message/41926/",
    "incident_type": "Network",
    "technology": "Amazon S3 network routing and storage",
    "triggering_change": "A capacity upgrade moved traffic from the primary network onto a smaller redundant network.",
    "impact": "Storage nodes became isolated and Amazon S3 experienced elevated error rates in the US-EAST-1 Region.",
    "cause": "The redundant network did not have capacity for the shifted traffic, causing unexpected node isolation.",
    "lesson": "Validate redundant-path capacity and use staged traffic shifts with a defined rollback before removing the primary path.",
    "searchable_text": "AWS network traffic shift capacity upgrade redundant network storage nodes isolated Amazon S3 outage routing rollback staged traffic.",
    "reviewed": False,
    "review_status": "pending-review",
    "availability": "historical snapshot",
}


class IncidentImportError(ValueError):
    """A source could not be converted into a safe normalized Incident Case."""


class AwsIncidentSourceAdapter:
    """Deterministic adapter for the curated AWS public incident snapshot."""

    source_key = "AWS"

    def acquire(self):
        return {**AWS_NETWORK_CASE, "retrieved_at": datetime.now(timezone.utc)}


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
        "retrieved_at": record.get("retrieved_at") or datetime.now(timezone.utc),
        "reviewed": False,
        "review_status": "pending-review",
        "source_error": None,
    }


def normalize_query(value):
    return " ".join(value.split()).casefold()


def pawcket(stage, weak=False):
    if weak:
        return "That is a lead, not proof. A keyword coincidence is not a Risk Finding—suspicious infrastructure has fooled better diagrams."
    messages = {
        "briefing": "Start with the path the traffic took. Networks do not become safer just because someone called one path redundant.",
        "lead": "The source supports a capacity lesson, not a claim about your local Affected System. Keep that distinction intact.",
        "explanation": "Plain version: the spare bridge was too small for everyone sent across it. Test the backup path before the main path goes away.",
        "finding": "Good. State what the evidence supports and what it does not; certainty cosplay is not a control.",
        "control": "A staged shift, capacity validation, and rollback threshold make a far less exciting outage story.",
    }
    return messages[stage]


@dataclass(frozen=True)
class SearchPage:
    results: list
    total: int
    page: int
    pages: int
    normalized_query: str


@dataclass(frozen=True)
class SearchResult:
    record: object
    record_type: str
    match_reason: str


class IncidentInvestigationService:
    def __init__(self, source_adapter=None):
        self.source_adapter = source_adapter or AwsIncidentSourceAdapter()

    def import_aws_case(self):
        try:
            record = normalize_import_record(self.source_adapter.acquire())
        except IncidentImportError:
            raise
        except Exception as exc:
            raise IncidentImportError("The AWS source is unavailable. The stored investigation data was not changed.") from exc
        case = db.session.scalar(db.select(IncidentCase).filter_by(original_url=AWS_NETWORK_CASE["original_url"]))
        if case is None:
            case = IncidentCase(**record)
            db.session.add(case)
        else:
            # A retry refreshes the pending snapshot but never silently republishes it.
            for field, value in record.items():
                if field not in {"reviewed", "review_status"}:
                    setattr(case, field, value)
            if case.review_status != "accepted":
                case.reviewed = False
                case.review_status = "pending-review"
        try:
            db.session.commit()
        except Exception as exc:
            db.session.rollback()
            raise IncidentImportError("The imported source could not be saved. The previous snapshot is still available.") from exc
        return case

    def ensure_aws_case(self):
        """Open the established demo path with the curated case already accepted."""
        case = db.session.scalar(db.select(IncidentCase).filter_by(original_url=AWS_NETWORK_CASE["original_url"]))
        if case is None:
            case = IncidentCase(**{**AWS_NETWORK_CASE, "reviewed": True, "review_status": "accepted"})
            db.session.add(case)
        else:
            case.reviewed = True
            case.review_status = "accepted"
        db.session.commit()
        return case

    def review_case(self, case, decision):
        if decision not in {"accept", "reject"}:
            raise ValueError("Choose whether to accept or reject the imported source.")
        case.review_status = "accepted" if decision == "accept" else "rejected"
        case.reviewed = decision == "accept"
        case.source_error = None
        try:
            db.session.commit()
        except Exception as exc:
            db.session.rollback()
            raise IncidentImportError("The source review could not be saved. Please try again.") from exc
        return case

    def search(self, original_query, source="", incident_type="", technology="", sort="relevance", page=1):
        normalized = normalize_query(original_query)
        if source and source not in SOURCE_OPTIONS:
            raise ValueError("Unknown source organization filter.")
        if incident_type and incident_type not in TYPE_OPTIONS:
            raise ValueError("Unknown incident type filter.")
        if sort not in SORT_OPTIONS:
            raise ValueError("Unknown sort option.")
        if page < 1:
            raise ValueError("Page must be a positive number.")
        statement = db.select(IncidentCase).where(IncidentCase.review_status == "accepted", IncidentCase.reviewed.is_(True))
        if normalized:
            terms = normalized.split()
            for term in terms:
                statement = statement.where(or_(IncidentCase.title.ilike(f"%{term}%"), IncidentCase.searchable_text.ilike(f"%{term}%")))
        if source:
            statement = statement.where(IncidentCase.source_organization == source)
        if incident_type:
            statement = statement.where(IncidentCase.incident_type == incident_type)
        if technology:
            statement = statement.where(IncidentCase.technology.ilike(f"%{technology.strip()}%"))
        score = literal(0)
        if normalized:
            score += case((func.lower(IncidentCase.title) == normalized, 100), else_=0)
            for term in normalized.split():
                score += case((func.lower(IncidentCase.title).like(f"%{term}%"), 20), else_=0)
                score += case((func.lower(IncidentCase.searchable_text).like(f"%{term}%"), 4), else_=0)
                score += case((func.lower(IncidentCase.technology).like(f"%{term}%"), 8), else_=0)
        if sort == "relevance": statement = statement.order_by(score.desc(), IncidentCase.title)
        elif sort == "newest": statement = statement.order_by(IncidentCase.published_date.desc())
        elif sort == "oldest": statement = statement.order_by(IncidentCase.published_date)
        else: statement = statement.order_by(IncidentCase.title)
        total = db.session.scalar(db.select(func.count()).select_from(statement.subquery()))
        pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
        if page > pages and total:
            raise ValueError("That search results page does not exist.")
        cases = db.session.scalars(statement.offset((page - 1) * PAGE_SIZE).limit(PAGE_SIZE)).all()
        results = [SearchResult(item, "Incident Case", self.match_reason(item, normalized)) for item in cases]
        # Existing Change-Risk Reviews are a second, explicitly labelled stored retrieval surface.
        if normalized and not any((source, incident_type, technology)):
            review_query = db.select(ChangeRiskReview).where(or_(ChangeRiskReview.title.ilike(f"%{normalized}%"), ChangeRiskReview.description.ilike(f"%{normalized}%"))).order_by(ChangeRiskReview.updated_at.desc()).limit(PAGE_SIZE)
            reviews = db.session.scalars(review_query).all()
            results.extend(SearchResult(item, "Change-Risk Review", "Change-Risk Review title or description match") for item in reviews)
            total += len(reviews)
        return SearchPage(results, total, page, pages, normalized)

    def match_reason(self, case, normalized):
        if normalized and normalized == case.title.casefold(): return "Exact Incident Case title match"
        if any(term in case.title.casefold() for term in normalized.split()): return "Incident Case title match"
        if any(term in case.technology.casefold() for term in normalized.split()): return "Affected technology match"
        return "Source evidence text match"

    def record_search(self, original_query, page, result_count, *, source="", incident_type="", technology="", sort="relevance", selected_case_id=None, selected_rank=None, event_type="search"):
        try:
            db.session.add(SearchTelemetry(original_query=original_query, normalized_query=normalize_query(original_query), filters={"source": source, "incident_type": incident_type, "technology": technology}, sort=sort, page=page, result_count=result_count, no_results=not bool(result_count), selected_case_id=selected_case_id, selected_rank=selected_rank, event_type=event_type))
            db.session.commit()
            return True
        except Exception:
            db.session.rollback()
            return False

    def record_activity(self, case_id, event_type):
        return self.record_search("", 1, 0, selected_case_id=case_id, selected_rank=1, sort="relevance", event_type=event_type)
