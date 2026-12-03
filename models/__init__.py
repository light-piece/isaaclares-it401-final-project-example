from dataclasses import dataclass
from datetime import datetime, timezone

from extensions import db


REVIEW_TITLE_MAX_LENGTH = 160
REVIEW_DESCRIPTION_MAX_LENGTH = 4000
REVIEW_NOTES_MAX_LENGTH = 4000


def utc_now():
    return datetime.now(timezone.utc)


class ControlledScenario(db.Model):
    __tablename__ = "controlled_scenarios"

    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(80), unique=True, nullable=False, index=True)
    title = db.Column(db.String(160), nullable=False)
    description = db.Column(db.Text, nullable=False)
    affected_system_name = db.Column(db.String(120), nullable=False)
    affected_system_role = db.Column(db.String(160), nullable=False)
    affected_system_context = db.Column(db.JSON, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)


class ChangeRiskReview(db.Model):
    __tablename__ = "change_risk_reviews"

    id = db.Column(db.String(36), primary_key=True)
    scenario_id = db.Column(
        db.Integer,
        db.ForeignKey("controlled_scenarios.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    title = db.Column(db.String(REVIEW_TITLE_MAX_LENGTH), nullable=False)
    description = db.Column(db.Text, nullable=False)
    # MySQL does not permit a database-level DEFAULT on TEXT columns.  Keep the
    # default in SQLAlchemy so new reviews still receive an empty string.
    operator_notes = db.Column(db.Text, nullable=False, default="")
    workflow_stage = db.Column(db.String(40), nullable=False, default="setup")
    outcome = db.Column(db.String(40))
    workflow_state = db.Column(db.JSON, nullable=False)
    affected_system_context = db.Column(db.JSON, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )

    scenario = db.relationship("ControlledScenario")
    intelligence_discovery = db.relationship(
        "IntelligenceDiscovery", uselist=False, cascade="all, delete-orphan"
    )
    evidence_artifacts = db.relationship(
        "EvidenceArtifact", cascade="all, delete-orphan", order_by="EvidenceArtifact.created_at"
    )
    audit_events = db.relationship(
        "AuditEvent",
        back_populates="review",
        cascade="all, delete-orphan",
        order_by="AuditEvent.created_at",
    )


class IntelligenceDiscovery(db.Model):
    """Latest bounded preview; candidates are not retained Evidence Artifacts."""

    __tablename__ = "intelligence_discoveries"
    review_id = db.Column(db.String(36), db.ForeignKey("change_risk_reviews.id", ondelete="CASCADE"), primary_key=True)
    token = db.Column(db.String(80), nullable=False)
    query_context = db.Column(db.JSON, nullable=False)
    candidates = db.Column(db.JSON, nullable=False)
    message = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)


class EvidenceArtifact(db.Model):
    __tablename__ = "evidence_artifacts"
    __table_args__ = (db.UniqueConstraint("review_id", "source", "external_identifier"),)

    id = db.Column(db.Integer, primary_key=True)
    review_id = db.Column(db.String(36), db.ForeignKey("change_risk_reviews.id", ondelete="CASCADE"), nullable=False)
    title = db.Column(db.String(160), nullable=False)
    description = db.Column(db.Text, nullable=False)
    operator_notes = db.Column(db.Text, nullable=False, default="")
    source = db.Column(db.String(40), nullable=False)
    source_url = db.Column(db.String(500), nullable=False)
    external_identifier = db.Column(db.String(40), nullable=False)
    retrieved_at = db.Column(db.String(80), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)
    source_data = db.Column(db.JSON, nullable=False)
    query_context = db.Column(db.JSON, nullable=False)
    match_scope = db.Column(db.String(40), nullable=False)


class AuditEvent(db.Model):
    __tablename__ = "audit_events"

    id = db.Column(db.Integer, primary_key=True)
    review_id = db.Column(
        db.String(36),
        db.ForeignKey("change_risk_reviews.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    event_type = db.Column(db.String(80), nullable=False)
    message = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)

    review = db.relationship("ChangeRiskReview", back_populates="audit_events")


class IncidentCase(db.Model):
    """Curated source material; only Incident Evidence starts an Incident Case."""

    __tablename__ = "incident_cases"

    id = db.Column(db.Integer, primary_key=True)
    source_organization = db.Column(db.String(80), nullable=False, index=True)
    source_type = db.Column(db.String(40), nullable=False)
    title = db.Column(db.String(240), nullable=False, index=True)
    published_date = db.Column(db.String(40), nullable=False)
    original_url = db.Column(db.String(500), nullable=False, unique=True)
    retrieved_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)
    incident_type = db.Column(db.String(80), nullable=False, index=True)
    technology = db.Column(db.String(160), nullable=False, index=True)
    triggering_change = db.Column(db.Text, nullable=False)
    impact = db.Column(db.Text, nullable=False)
    cause = db.Column(db.Text, nullable=False)
    lesson = db.Column(db.Text, nullable=False)
    searchable_text = db.Column(db.Text, nullable=False)
    reviewed = db.Column(db.Boolean, nullable=False, default=False, index=True)
    review_status = db.Column(db.String(30), nullable=False, default="pending-review", index=True)
    availability = db.Column(db.String(30), nullable=False, default="snapshot")
    source_error = db.Column(db.Text, nullable=True)


class EvidenceRevision(db.Model):
    """An immutable source payload with a separate publication decision."""

    __tablename__ = "evidence_revisions"

    id = db.Column(db.Integer, primary_key=True)
    incident_case_id = db.Column(db.Integer, db.ForeignKey("incident_cases.id"), nullable=False, index=True)
    payload = db.Column(db.JSON, nullable=False)
    review_status = db.Column(db.String(30), nullable=False, default="pending-review", index=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)
    case = db.relationship("IncidentCase")


class InvestigationRun(db.Model):
    """Browser-owned progress and the exact evidence used by one investigation."""

    __tablename__ = "investigation_runs"

    id = db.Column(db.String(36), primary_key=True)
    browser_id = db.Column(db.String(36), nullable=False, index=True)
    incident_case_id = db.Column(db.Integer, db.ForeignKey("incident_cases.id"), nullable=False)
    state = db.Column(db.JSON, nullable=False)
    started_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)
    case = db.relationship("IncidentCase")


class EvidenceSummary(db.Model):
    """One successfully validated generation and its exact retained inputs."""

    __tablename__ = "evidence_summaries"

    id = db.Column(db.Integer, primary_key=True)
    run_id = db.Column(db.String(36), db.ForeignKey("investigation_runs.id"), nullable=False, index=True)
    brief_id = db.Column(db.Integer, db.ForeignKey("investigation_briefs.id"), nullable=False, index=True)
    output = db.Column(db.JSON, nullable=False)
    context = db.Column(db.JSON, nullable=False)
    source_mapping = db.Column(db.JSON, nullable=False)
    fixed_request = db.Column(db.Text, nullable=False)
    provider = db.Column(db.String(40), nullable=False)
    model = db.Column(db.String(120), nullable=False)
    prompt_version = db.Column(db.String(40), nullable=False)
    schema_version = db.Column(db.String(40), nullable=False)
    context_version = db.Column(db.String(40), nullable=False)
    settings = db.Column(db.JSON, nullable=False)
    input_fingerprint = db.Column(db.String(64), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)


class EvidenceSummaryAction(db.Model):
    """Durable submission receipt; never stores an unsaved provider response."""

    __tablename__ = "evidence_summary_actions"

    id = db.Column(db.String(36), primary_key=True)
    run_id = db.Column(db.String(36), db.ForeignKey("investigation_runs.id"), nullable=False, index=True)
    summary_id = db.Column(db.Integer, db.ForeignKey("evidence_summaries.id"), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)


class DecisionSupportRecord(db.Model):
    """Operator response to an evidence-grounded next-step comparison."""

    __tablename__ = "decision_support_records"

    id = db.Column(db.Integer, primary_key=True)
    run_id = db.Column(
        db.String(36), db.ForeignKey("investigation_runs.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    brief_id = db.Column(
        db.Integer, db.ForeignKey("investigation_briefs.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    summary_id = db.Column(
        db.Integer, db.ForeignKey("evidence_summaries.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    decision = db.Column(db.String(30), nullable=False)
    selected_option = db.Column(db.String(40), nullable=True)
    recommendation_snapshot = db.Column(db.JSON, nullable=False)
    displayed_confidence = db.Column(db.String(20), nullable=False)
    usefulness_rating = db.Column(db.Integer, nullable=False)
    comment = db.Column(db.Text, nullable=False, default="")
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)


class SearchTelemetry(db.Model):
    __tablename__ = "search_telemetry"

    id = db.Column(db.Integer, primary_key=True)
    original_query = db.Column(db.Text, nullable=False)
    normalized_query = db.Column(db.Text, nullable=False)
    filters = db.Column(db.JSON, nullable=False)
    sort = db.Column(db.String(20), nullable=False)
    page = db.Column(db.Integer, nullable=False)
    result_count = db.Column(db.Integer, nullable=False)
    no_results = db.Column(db.Boolean, nullable=False)
    selected_case_id = db.Column(db.Integer, db.ForeignKey("incident_cases.id"), nullable=True)
    selected_rank = db.Column(db.Integer, nullable=True)
    event_type = db.Column(db.String(30), nullable=False, default="search")
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)


class InvestigationBrief(db.Model):
    __tablename__ = "investigation_briefs"

    id = db.Column(db.Integer, primary_key=True)
    incident_case_id = db.Column(db.Integer, db.ForeignKey("incident_cases.id"), nullable=False)
    risk_finding = db.Column(db.Text, nullable=False)
    uncertainty = db.Column(db.Text, nullable=False)
    preventative_control = db.Column(db.Text, nullable=False)
    missing_control = db.Column(db.Text, nullable=False)
    next_checks = db.Column(db.Text, nullable=False)
    source_organization = db.Column(db.String(80), nullable=True)
    source_type = db.Column(db.String(40), nullable=True)
    source_url = db.Column(db.String(500), nullable=True)
    published_date = db.Column(db.String(40), nullable=True)
    triggering_change = db.Column(db.Text, nullable=True)
    impact = db.Column(db.Text, nullable=True)
    change_ticket = db.Column(db.String(40), nullable=True)
    associated_change_title = db.Column(db.String(240), nullable=True)
    associated_change_risk_level = db.Column(db.String(20), nullable=True)
    associated_change_review_status = db.Column(db.String(40), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utc_now)
    incident_case = db.relationship("IncidentCase")


@dataclass(frozen=True)
class ApprovalRecord:
    area: str
    status: str

    @classmethod
    def from_dict(cls, values):
        return cls(**values)


@dataclass(frozen=True)
class ITChange:
    title: str
    change_type: str
    risk_level: str
    affected_system: str
    scheduled_window: str
    summary: str
    risk_signals: tuple[str, ...]
    mitigation: str
    rollback_plan: str
    change_owner: str
    change_ticket: str
    review_status: str
    approval_records: tuple[ApprovalRecord, ...]
    audit_trail: tuple[str, ...]

    @classmethod
    def from_dict(cls, values):
        return cls(
            **{
                **values,
                "risk_signals": tuple(values["risk_signals"]),
                "approval_records": tuple(
                    ApprovalRecord.from_dict(record)
                    for record in values["approval_records"]
                ),
                "audit_trail": tuple(values["audit_trail"]),
            }
        )
