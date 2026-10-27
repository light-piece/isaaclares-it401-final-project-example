"""Curated evidence publication and immutable reviewed source revisions."""
from datetime import datetime, timezone

from extensions import db
from models import EvidenceRevision, IncidentCase
from services.evidence_catalog import CATALOG


SOURCE_FIELDS = (
    "source_organization", "source_type", "title", "published_date", "original_url",
    "incident_type", "technology", "triggering_change", "impact", "cause", "lesson",
    "searchable_text", "availability",
)


def source_snapshot(case):
    revision = db.session.scalar(
        db.select(EvidenceRevision).filter_by(incident_case_id=case.id, review_status="accepted")
        .order_by(EvidenceRevision.id.desc())
    )
    if revision:
        return {**revision.payload, "revision_id": revision.id}
    teaching = next((record for record in CATALOG if record["original_url"] == case.original_url), {})
    return {**teaching, **{field: getattr(case, field) for field in SOURCE_FIELDS},
            "retrieved_at": case.retrieved_at.isoformat(), "document_format": "Source report"}


def pending_revision(case):
    return db.session.scalar(
        db.select(EvidenceRevision).filter_by(incident_case_id=case.id, review_status="pending-review")
        .order_by(EvidenceRevision.id.desc())
    )


def store_pending(record):
    """Stage a replacement without changing the accepted searchable projection."""
    payload = dict(record)
    retrieved_at = payload.pop("retrieved_at", None) or datetime.now(timezone.utc)
    payload = {key: value for key, value in payload.items()
               if key not in ("reviewed", "review_status", "source_error")}
    payload["retrieved_at"] = retrieved_at.isoformat() if isinstance(retrieved_at, datetime) else retrieved_at
    case = db.session.scalar(db.select(IncidentCase).filter_by(original_url=record["original_url"]))
    if case is None:
        case = IncidentCase(**{field: record[field] for field in SOURCE_FIELDS},
                            retrieved_at=retrieved_at, reviewed=False, review_status="pending-review")
        db.session.add(case)
        db.session.flush()
    elif case.reviewed and not db.session.scalar(db.select(EvidenceRevision).filter_by(
        incident_case_id=case.id, review_status="accepted")):
        db.session.add(EvidenceRevision(incident_case_id=case.id,
            payload=source_snapshot(case), review_status="accepted"))
    pending = pending_revision(case)
    unchanged = pending and {key: value for key, value in pending.payload.items() if key != "retrieved_at"} == {
        key: value for key, value in payload.items() if key != "retrieved_at"}
    if not unchanged:
        if pending:
            pending.review_status = "superseded"
        db.session.add(EvidenceRevision(incident_case_id=case.id, payload=payload))
    db.session.commit()
    return case


def publish_revision(case, revision, decision):
    if revision is None or revision.incident_case_id != case.id or revision.review_status != "pending-review":
        raise ValueError("This snapshot is no longer awaiting review. Open the current review queue.")
    # Lock the searchable projection and atomically claim this pending revision.
    # The conditional update also protects SQLite, where FOR UPDATE is ignored.
    db.session.execute(db.select(IncidentCase).where(IncidentCase.id == case.id)
        .with_for_update().execution_options(populate_existing=True)).scalar_one()
    claimed = db.session.execute(db.update(EvidenceRevision).where(
        EvidenceRevision.id == revision.id, EvidenceRevision.review_status == "pending-review")
        .values(review_status="accepted" if decision == "accept" else "rejected"))
    if claimed.rowcount != 1:
        db.session.rollback()
        raise ValueError("This snapshot was already reviewed. Reload the review queue.")
    if decision == "accept":
        for previous in db.session.scalars(db.select(EvidenceRevision).filter_by(
            incident_case_id=case.id, review_status="accepted")):
            if previous is not revision:
                previous.review_status = "superseded"
        for field in SOURCE_FIELDS:
            setattr(case, field, revision.payload[field])
        case.retrieved_at = datetime.fromisoformat(revision.payload["retrieved_at"])
        case.reviewed = True
        case.review_status = "accepted"
    elif not case.reviewed:
        case.review_status = "rejected"
    db.session.commit()


def correct_legacy_aws_attribution():
    """Repair the original mixed demo before either entry point creates EBS."""
    # Correct the original demo's mixed attribution without changing saved briefs.
    legacy = db.session.scalar(db.select(IncidentCase).filter_by(
        original_url="https://aws.amazon.com/message/41926/",
        title="AWS network traffic shift isolated storage nodes"))
    corrected = db.session.scalar(db.select(IncidentCase).filter_by(
        original_url="https://aws.amazon.com/message/65648/"))
    if legacy and not corrected:
        if not db.session.scalar(db.select(EvidenceRevision).filter_by(incident_case_id=legacy.id)):
            db.session.add(EvidenceRevision(incident_case_id=legacy.id,
                payload=source_snapshot(legacy), review_status="superseded"))
        legacy.original_url = "https://aws.amazon.com/message/65648/"
        if legacy.reviewed:
            original = CATALOG[0]
            for field in SOURCE_FIELDS:
                setattr(legacy, field, original[field])
            db.session.add(EvidenceRevision(incident_case_id=legacy.id,
                payload={**original, "retrieved_at": legacy.retrieved_at.isoformat()}, review_status="accepted"))
        db.session.flush()


def seed_reviewed_catalog():
    """Publish missing checked-in records; existing Operator decisions win."""
    correct_legacy_aws_attribution()
    for record in CATALOG:
        case = db.session.scalar(db.select(IncidentCase).filter_by(original_url=record["original_url"]))
        if case is not None:
            continue
        case = IncidentCase(**{field: record[field] for field in SOURCE_FIELDS},
                            reviewed=True, review_status="accepted")
        db.session.add(case)
        db.session.flush()
        db.session.add(EvidenceRevision(incident_case_id=case.id,
            payload={**record, "retrieved_at": case.retrieved_at.isoformat()}, review_status="accepted"))
    db.session.commit()
