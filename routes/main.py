from dataclasses import replace
import json
import os
import re
from uuid import uuid4

from flask import abort, redirect, render_template, request, session, url_for
from sqlalchemy.exc import SQLAlchemyError

from extensions import db
from routes.bind_intelligence import register_intelligence_routes
from models import (
    REVIEW_DESCRIPTION_MAX_LENGTH,
    REVIEW_NOTES_MAX_LENGTH,
    REVIEW_TITLE_MAX_LENGTH,
    AuditEvent,
    ChangeRiskReview,
    ControlledScenario,
    ITChange,
)
from services.bind_remediation_workflow import (
    BindRemediationWorkflow,
    DeterministicAnsibleExecutionAdapter,
    DeterministicDnsVerificationAdapter,
    DeterministicLabInspectionAdapter,
)
from services.docker_bind_lab import (
    DockerAnsibleExecutionAdapter,
    DockerDnsVerificationAdapter,
    DockerLabInspectionAdapter,
)
from services.explanation_service import GroundedExplanationService
from services.cisa_kev_service import CisaKevService, CisaKevSourceError
from services.controlled_bind_scenario import (
    BIND_SCENARIO,
    is_registered_bind_scenario,
)
from services.nvd_service import (
    NvdConfigurationError,
    NvdNotFoundError,
    NvdRateLimitError,
    NvdService,
    NvdSourceError,
)
from services.incident_investigation import (
    IncidentImportError, IncidentInvestigationService, SOURCE_OPTIONS, SOURCE_TYPE_OPTIONS, SORT_OPTIONS, TYPE_OPTIONS, pawcket,
)
from models import IncidentCase, InvestigationBrief


RISK_RANK = {"High": 0, "Medium": 1, "Low": 2}
CHANGE_TYPES = ("Firewall", "DNS", "Access", "Patching", "Deployment", "Server Config")
SAVED_REVIEW_STAGES = (
    "setup", "inspect", "identify", "explain", "build", "review", "approve",
    "apply", "verify", "conclude", "recover", "verify-restored", "complete-ready",
    "recovered-ready", "complete", "complete-recovered",
)
SAVED_REVIEW_OUTCOMES = {
    "completed": "Completed",
    "recovered": "Recovered",
    "in-progress": "In progress",
}
EVIDENCE_SOURCES = {"NVD": "NVD", "CISA KEV": "CISA KEV"}
EVIDENCE_TYPES = {
    "vulnerability": "Vulnerability record",
    "known-exploitation": "Known exploitation enrichment",
}
REVIEW_QUESTIONS = ("affected", "serious", "action")
REVIEW_FIELD_LIMITS = {
    "title": REVIEW_TITLE_MAX_LENGTH,
    "description": REVIEW_DESCRIPTION_MAX_LENGTH,
    "operator_notes": REVIEW_NOTES_MAX_LENGTH,
}
DATABASE_RECOVERY_MESSAGE = (
    "The saved review could not be changed. Your previous data is still available; "
    "please try again."
)


def _saved_review_filter(request_args, name, allowed, *, aliases=()):
    value = next(
        (request_args.get(key, "").strip() for key in (name, *aliases) if request_args.get(key, "").strip()),
        "",
    )
    if value and value not in allowed:
        abort(400, description=f"Unknown saved review filter: {name}.")
    return value


def _evidence_type(artifact):
    return "known-exploitation" if artifact.source_data.get("kev") else "vulnerability"


def _evidence_sources(artifact):
    sources = {artifact.source}
    if artifact.source_data.get("kev"):
        sources.add("CISA KEV")
    return sources


def _matches_evidence(artifact, source, evidence_type, cve, query):
    if source and source not in _evidence_sources(artifact):
        return False
    if evidence_type and _evidence_type(artifact) != evidence_type:
        return False
    if cve and artifact.external_identifier.upper() != cve.upper():
        return False
    if query and query.casefold() not in f"{artifact.title} {artifact.description}".casefold():
        return False
    return True


def validate_review_metadata(form):
    values = {
        "title": form.get("title", ""),
        "description": form.get("description", ""),
        "operator_notes": form.get("operator_notes", ""),
    }
    errors = []
    if not values["title"].strip():
        errors.append("Title is required.")
    elif len(values["title"].strip()) > REVIEW_TITLE_MAX_LENGTH:
        errors.append(f"Title must be {REVIEW_TITLE_MAX_LENGTH} characters or fewer.")
    if not values["description"].strip():
        errors.append("Description is required.")
    elif len(values["description"].strip()) > REVIEW_DESCRIPTION_MAX_LENGTH:
        errors.append(
            f"Description must be {REVIEW_DESCRIPTION_MAX_LENGTH} characters or fewer."
        )
    if len(values["operator_notes"].strip()) > REVIEW_NOTES_MAX_LENGTH:
        errors.append(
            f"Operator notes must be {REVIEW_NOTES_MAX_LENGTH} characters or fewer."
        )
    return values, errors


def commit_database_changes():
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        return False
    return True


def load_it_changes(data_dir):
    with open(os.path.join(data_dir, "it_changes.json"), encoding="utf-8") as data_file:
        return [ITChange.from_dict(item) for item in json.load(data_file)]


def register_routes(app):
    register_intelligence_routes(app)
    if app.config.get("BIND_ADAPTER_MODE") == "local-docker":
        bind_adapters = (
            DockerLabInspectionAdapter(),
            DockerAnsibleExecutionAdapter(),
            DockerDnsVerificationAdapter(),
        )
    else:
        bind_adapters = (
            DeterministicLabInspectionAdapter(),
            DeterministicAnsibleExecutionAdapter(),
            DeterministicDnsVerificationAdapter(
                lambda: app.config.get("BIND_VERIFICATION_OUTCOMES", {})
            ),
        )
    app.extensions["bind_remediation_workflow"] = BindRemediationWorkflow(
        inspection=bind_adapters[0],
        ansible=bind_adapters[1],
        verification=bind_adapters[2],
        explanation=GroundedExplanationService(app.config.get("AI_EXPLANATION_PROVIDER")),
    )
    app.extensions["incident_investigation_service"] = IncidentInvestigationService()

    def explanation_context(review):
        return {
            "external_intelligence": [
                {
                    "source": artifact.source,
                    "identifier": artifact.external_identifier,
                    "title": artifact.title,
                    "description": artifact.description,
                    "retrieved_at": artifact.retrieved_at,
                    "source_data": artifact.source_data,
                }
                for artifact in review.evidence_artifacts
            ]
        }

    def render_bind_workflow(page, status_code=200, action_url=None, review=None):
        return render_template(
            "bind_remediation.html",
            page=page,
            action_url=action_url or url_for("bind_remediation_action"),
            review=review,
        ), status_code

    @app.route("/")
    def index():
        return render_template("index.html")

    @app.get("/prototype/investigation")
    def investigation_prototype():
        """Throwaway A4 product-direction prototype; intentionally not production."""
        variant = request.args.get("variant", "A").upper()
        if variant not in {"A", "B", "C", "D"}:
            variant = "A"
        return render_template("investigation_prototype.html", variant=variant)

    @app.route("/investigations", methods=("GET", "POST"))
    def investigations():
        service = app.extensions["incident_investigation_service"]
        if request.method == "POST":
            case = service.ensure_aws_case()
            session["investigation"] = {"case_id": case.id, "stage": "briefing"}
            return redirect(url_for("investigations"), code=303)
        state = session.get("investigation")
        case = db.session.get(IncidentCase, state["case_id"]) if state else None
        return render_template("investigations.html", case=case, state=state, pawcket_message=pawcket("briefing"))

    @app.route("/investigations/import", methods=("GET", "POST"))
    def import_investigation():
        service = app.extensions["incident_investigation_service"]
        if request.method == "GET":
            return render_template("investigation_import.html", case=None, error=None)
        if request.form.get("source", "AWS").strip().upper() != "AWS":
            return render_template("investigation_import.html", case=None, error="Only the curated AWS source is available in this release."), 422
        try:
            case = service.import_aws_case()
        except (IncidentImportError, ValueError) as exc:
            return render_template("investigation_import.html", case=None, error=str(exc)), 503
        return render_template("investigation_import.html", case=case, error=None)

    @app.post("/investigations/<int:case_id>/review")
    def review_investigation(case_id):
        case = db.session.get(IncidentCase, case_id)
        if case is None:
            abort(404)
        try:
            app.extensions["incident_investigation_service"].review_case(case, request.form.get("decision", ""))
        except (IncidentImportError, ValueError) as exc:
            return render_template("investigation_import.html", case=case, error=str(exc)), 422
        return redirect(url_for("investigations"), code=303)

    @app.get("/investigations/search")
    def investigation_search():
        service = app.extensions["incident_investigation_service"]
        original_query = request.args.get("q", "")
        source = request.args.get("source", "").strip()
        source_type = request.args.get("source_type", "").strip()
        incident_type = request.args.get("incident_type", "").strip()
        technology = request.args.get("technology", "").strip()
        sort = request.args.get("sort", "relevance").strip()
        try:
            page = int(request.args.get("page", "1"))
            result = service.search(original_query, source, incident_type, technology, sort, page, source_type=source_type)
        except (ValueError, TypeError) as exc:
            abort(400, description=str(exc))
        except (SQLAlchemyError, RuntimeError):
            db.session.rollback()
            return render_template(
                "investigation_search.html",
                search=None,
                sources=SOURCE_OPTIONS,
                source_types=SOURCE_TYPE_OPTIONS,
                types=TYPE_OPTIONS,
                sorts=SORT_OPTIONS,
                values=request.args,
                message="The search could not be completed. Stored investigation data is still available; please try again.",
            ), 503
        if not result.normalized_query and not any((source, source_type, incident_type, technology)):
            return render_template("investigation_search.html", search=None, sources=SOURCE_OPTIONS, source_types=SOURCE_TYPE_OPTIONS, types=TYPE_OPTIONS, sorts=SORT_OPTIONS, values=request.args, message="Enter a search term or choose a filter to browse reviewed Incident Cases."), 400
        telemetry_ok = service.record_search(original_query, result.page, result.total, source=source, source_type=source_type, incident_type=incident_type, technology=technology, sort=sort)
        return render_template("investigation_search.html", search=result, sources=SOURCE_OPTIONS, source_types=SOURCE_TYPE_OPTIONS, types=TYPE_OPTIONS, sorts=SORT_OPTIONS, values=request.args, telemetry_ok=telemetry_ok)

    @app.route("/investigations/<int:case_id>", methods=("GET", "POST"))
    def investigate_case(case_id):
        case = db.session.get(IncidentCase, case_id)
        if case is None:
            abort(404)
        state = session.get("investigation", {"case_id": case.id, "stage": "briefing"})
        if state.get("case_id") != case.id:
            state = {"case_id": case.id, "stage": "briefing"}
        stage = state.get("stage", "briefing")
        if request.method == "POST":
            action = request.form.get("action")
            if action == "discover":
                stage = "discovery"
            elif action == "inspect" and stage == "discovery":
                stage = "lead-inspection"
                app.extensions["incident_investigation_service"].record_activity(case.id, "lead-inspected")
            elif action == "explain" and stage == "lead-inspection":
                stage = "explanation"
            elif action == "finding":
                if request.form.get("lead_strength") == "weak":
                    return render_template("investigate_case.html", case=case, stage="explanation", changes=load_it_changes(app.config["DATA_DIR"]), pawcket_message=pawcket("finding", weak=True), error="A weak product match cannot become a Risk Finding."), 422
                elif request.form.get("lead_strength") == "thin" and stage == "explanation":
                    state["outcome"] = "insufficient-evidence"
                    stage = "insufficient-evidence"
                    app.extensions["incident_investigation_service"].record_activity(case.id, "insufficient-evidence")
                else:
                    state["risk_finding"] = "A network change can isolate dependent nodes when the redundant path lacks validated capacity."
                    state["uncertainty"] = request.form.get("uncertainty", "This public Incident Case does not prove the local Affected System is affected.").strip()
                    stage = "control"
                    app.extensions["incident_investigation_service"].record_activity(case.id, "finding-connected")
            elif action == "control":
                state["preventative_control"] = request.form.get("preventative_control", "Validate redundant-path capacity, stage traffic shifts, and define rollback thresholds.").strip()
                stage = "brief-ready"
            elif action == "brief" and stage == "brief-ready":
                changes = load_it_changes(app.config["DATA_DIR"])
                selected_change = next((change for change in changes if change.change_ticket == request.form.get("change_ticket")), None)
                if selected_change is None:
                    return render_template("investigate_case.html", case=case, stage=stage, changes=changes, pawcket_message=pawcket("control"), error="Choose an existing proposed IT Change before creating the brief."), 422
                brief = InvestigationBrief(
                    incident_case_id=case.id,
                    risk_finding=state["risk_finding"],
                    uncertainty=state["uncertainty"],
                    preventative_control=state["preventative_control"],
                    missing_control="Validated redundant-path capacity and a staged traffic-shift control were missing.",
                    next_checks="Measure redundant-path capacity; rehearse staged traffic movement; verify rollback before the primary path changes.",
                    source_organization=case.source_organization,
                    source_type=case.source_type,
                    source_url=case.original_url,
                    published_date=case.published_date,
                    triggering_change=case.triggering_change,
                    impact=case.impact,
                    change_ticket=selected_change.change_ticket,
                    associated_change_title=selected_change.title,
                    associated_change_risk_level=selected_change.risk_level,
                    associated_change_review_status=selected_change.review_status,
                )
                db.session.add(brief)
                if not commit_database_changes():
                    return render_template("investigate_case.html", case=case, stage=stage, changes=changes, pawcket_message=pawcket("control"), error=DATABASE_RECOVERY_MESSAGE), 503
                state["brief_id"] = brief.id; stage = "complete"
                app.extensions["incident_investigation_service"].record_activity(case.id, "brief-created")
            state["stage"] = stage; session["investigation"] = state; session.modified = True
            return redirect(url_for("investigate_case", case_id=case.id), code=303)
        brief = db.session.get(InvestigationBrief, state.get("brief_id")) if state.get("brief_id") else None
        message_stage = "control" if stage in ("brief-ready", "complete") else "explanation" if stage in ("lead-inspection", "explanation", "insufficient-evidence") else "briefing"
        return render_template("investigate_case.html", case=case, stage=stage, brief=brief, changes=load_it_changes(app.config["DATA_DIR"]), pawcket_message=pawcket(message_stage))

    @app.route("/explore")
    def explore():
        data_path = os.path.join(app.config["DATA_DIR"], "it_changes.json")
        changes = load_it_changes(app.config["DATA_DIR"])

        selected_risk = request.args.get("risk_level", "")
        selected_change_type = request.args.get("change_type", "")

        if selected_risk and selected_risk not in RISK_RANK:
            abort(400, description="Unknown risk level filter.")
        if selected_change_type and selected_change_type not in CHANGE_TYPES:
            abort(400, description="Unknown change type filter.")

        if selected_risk:
            changes = [change for change in changes if change.risk_level == selected_risk]
        if selected_change_type:
            changes = [
                change for change in changes if change.change_type == selected_change_type
            ]

        changes.sort(key=lambda change: (RISK_RANK[change.risk_level], change.title))
        risk_counts = {
            risk_level: sum(1 for change in changes if change.risk_level == risk_level)
            for risk_level in RISK_RANK
        }

        return render_template(
            "explore.html",
            changes=changes,
            risk_levels=RISK_RANK.keys(),
            change_types=CHANGE_TYPES,
            selected_risk=selected_risk,
            selected_change_type=selected_change_type,
            risk_counts=risk_counts,
        )

    @app.get("/bind-remediation")
    def bind_remediation():
        workflow = app.extensions["bind_remediation_workflow"]
        page = workflow.open(session.get("bind_remediation"))
        session["bind_remediation"] = page.saved_review
        return render_bind_workflow(page)

    @app.post("/bind-remediation/actions")
    def bind_remediation_action():
        workflow = app.extensions["bind_remediation_workflow"]
        result = workflow.submit(session.get("bind_remediation"), request.form)
        session["bind_remediation"] = result.saved_review
        session.modified = True
        if not result.accepted:
            return render_bind_workflow(result.page, result.status_code)
        return redirect(url_for("bind_remediation"), code=result.status_code)

    @app.get("/reviews")
    def saved_reviews():
        reviews = db.session.scalars(
            db.select(ChangeRiskReview).order_by(ChangeRiskReview.created_at.desc())
        ).all()
        stage = _saved_review_filter(
            request.args, "stage", SAVED_REVIEW_STAGES, aliases=("workflow_stage",)
        )
        outcome = _saved_review_filter(
            request.args, "outcome", tuple(SAVED_REVIEW_OUTCOMES)
        )
        source = _saved_review_filter(request.args, "source", tuple(EVIDENCE_SOURCES))
        evidence_type = _saved_review_filter(
            request.args, "evidence_type", tuple(EVIDENCE_TYPES)
        )
        cve = request.args.get("cve", "").strip().upper()
        query = request.args.get("q", "").strip()

        results = []
        for review in reviews:
            if stage and review.workflow_stage != stage:
                continue
            if outcome == "in-progress" and review.outcome is not None:
                continue
            if outcome and outcome != "in-progress" and review.outcome != outcome:
                continue
            review_text_matches = not query or query.casefold() in (
                f"{review.title} {review.description}"
            ).casefold()
            matching_evidence = [
                artifact
                for artifact in review.evidence_artifacts
                if _matches_evidence(artifact, source, evidence_type, cve, query)
            ]
            evidence_filters_active = any((source, evidence_type, cve))
            if not review_text_matches and not matching_evidence:
                continue
            if evidence_filters_active and not matching_evidence:
                continue
            results.append(
                {
                    "review": review,
                    "evidence": matching_evidence if query or evidence_filters_active else review.evidence_artifacts,
                }
            )

        return render_template(
            "saved_reviews.html",
            reviews=results,
            selected_filters={
                "stage": stage,
                "outcome": outcome,
                "source": source,
                "evidence_type": evidence_type,
                "cve": cve,
                "q": query,
            },
            review_stages=SAVED_REVIEW_STAGES,
            review_outcomes=SAVED_REVIEW_OUTCOMES,
            evidence_sources=EVIDENCE_SOURCES,
            evidence_types=EVIDENCE_TYPES,
        )

    @app.route("/reviews/new", methods=("GET", "POST"))
    def start_bind_review():
        metadata, errors = validate_review_metadata(request.form)
        form_values = {
            **metadata,
            "scenario": request.form.get(
                "scenario", BIND_SCENARIO["key"] if request.method == "GET" else ""
            ),
        }
        if request.method == "GET":
            errors = []
        if request.method == "POST":
            title = form_values["title"].strip()
            description = form_values["description"].strip()
            if form_values["scenario"] != BIND_SCENARIO["key"]:
                errors.append("Choose the registered controlled-lab scenario.")
            scenario = db.session.scalar(
                db.select(ControlledScenario).filter_by(key=BIND_SCENARIO["key"])
            )
            if not is_registered_bind_scenario(scenario):
                errors.append(
                    "The controlled BIND scenario is not initialized. Run the seed-bind-scenario command."
                )
            if not errors:
                page = app.extensions["bind_remediation_workflow"].open(None)
                review = ChangeRiskReview(
                    id=str(uuid4()),
                    scenario=scenario,
                    title=title,
                    description=description,
                    operator_notes=form_values["operator_notes"].strip(),
                    workflow_stage=page.current_stage,
                    outcome=page.outcome,
                    workflow_state=page.saved_review,
                    affected_system_context={
                        "name": scenario.affected_system_name,
                        "role": scenario.affected_system_role,
                        **scenario.affected_system_context,
                    },
                )
                review.audit_events.append(
                    AuditEvent(
                        event_type="review-created",
                        message="Change-Risk Review created for the controlled BIND learning scenario.",
                    )
                )
                db.session.add(review)
                if not commit_database_changes():
                    errors.append(DATABASE_RECOVERY_MESSAGE)
                    return render_template(
                        "start_bind_review.html",
                        form_values=form_values,
                        errors=errors,
                        scenario=BIND_SCENARIO,
                        field_limits=REVIEW_FIELD_LIMITS,
                    ), 503
                return redirect(url_for("saved_review_detail", review_id=review.id), code=303)
        return render_template(
            "start_bind_review.html",
            form_values=form_values,
            errors=errors,
            scenario=BIND_SCENARIO,
            field_limits=REVIEW_FIELD_LIMITS,
        ), 422 if errors else 200

    @app.get("/reviews/<review_id>")
    def saved_review_detail(review_id):
        review = db.get_or_404(ChangeRiskReview, review_id)
        return render_template("saved_review_detail.html", review=review)

    @app.route("/reviews/<review_id>/edit", methods=("GET", "POST"))
    def edit_saved_review(review_id):
        review = db.get_or_404(ChangeRiskReview, review_id)
        if request.method == "GET":
            form_values = {
                "title": review.title,
                "description": review.description,
                "operator_notes": review.operator_notes,
            }
            errors = []
        else:
            form_values, errors = validate_review_metadata(request.form)
            if not errors:
                review.title = form_values["title"].strip()
                review.description = form_values["description"].strip()
                review.operator_notes = form_values["operator_notes"].strip()
                review.audit_events.append(
                    AuditEvent(
                        event_type="review-metadata-edited",
                        message="Review title, description, or Operator notes edited.",
                    )
                )
                if not commit_database_changes():
                    errors.append(DATABASE_RECOVERY_MESSAGE)
                else:
                    return redirect(
                        url_for("saved_review_detail", review_id=review.id), code=303
                    )
        return render_template(
            "edit_saved_review.html",
            review=review,
            form_values=form_values,
            errors=errors,
            field_limits=REVIEW_FIELD_LIMITS,
        ), 503 if DATABASE_RECOVERY_MESSAGE in errors else 422 if errors else 200

    @app.route("/reviews/<review_id>/delete", methods=("GET", "POST"))
    def delete_saved_review(review_id):
        review = db.get_or_404(ChangeRiskReview, review_id)
        if request.method == "POST":
            db.session.delete(review)
            if not commit_database_changes():
                review = db.get_or_404(ChangeRiskReview, review_id)
                return render_template(
                    "delete_saved_review.html",
                    review=review,
                    error=DATABASE_RECOVERY_MESSAGE,
                ), 503
            return redirect(url_for("saved_reviews"), code=303)
        return render_template("delete_saved_review.html", review=review, error=None)

    @app.get("/reviews/<review_id>/workflow")
    def resume_saved_review(review_id):
        review = db.get_or_404(ChangeRiskReview, review_id)
        page = app.extensions["bind_remediation_workflow"].open(review.workflow_state)
        return render_bind_workflow(
            page,
            action_url=url_for("submit_saved_review", review_id=review.id),
            review=review,
        )

    @app.post("/reviews/<review_id>/workflow/actions")
    def submit_saved_review(review_id):
        review = db.session.scalar(
            db.select(ChangeRiskReview).where(ChangeRiskReview.id == review_id).with_for_update()
        )
        if review is None:
            abort(404)
        workflow = app.extensions["bind_remediation_workflow"]
        result = workflow.submit(
            review.workflow_state,
            request.form,
            explanation_context=explanation_context(review),
        )
        if not result.accepted:
            return render_bind_workflow(
                result.page,
                result.status_code,
                url_for("submit_saved_review", review_id=review.id),
                review,
            )
        previous_page = workflow.open(review.workflow_state)
        previous_stage = review.workflow_stage
        review.workflow_state = result.saved_review
        review.workflow_stage = result.page.current_stage
        review.outcome = result.page.outcome
        message = (
            result.page.audit_trail[-1]
            if result.page.audit_trail
            else "Controlled local demonstration reset"
        )
        db.session.add(AuditEvent(
            review_id=review.id,
            event_type="workflow-transition",
            message=f"{previous_stage} → {result.page.current_stage}: {message}",
        ))
        if not commit_database_changes():
            return render_bind_workflow(
                replace(previous_page, error=DATABASE_RECOVERY_MESSAGE),
                503,
                url_for("submit_saved_review", review_id=review_id),
                review,
            )
        return redirect(
            url_for("resume_saved_review", review_id=review.id),
            code=result.status_code,
        )

    @app.route("/prototype/external-intelligence")
    def external_intelligence_prototype():
        """Throwaway visual prototype; enabled only with PROTOTYPE_MODE=1."""
        if not app.config.get("PROTOTYPE_MODE"):
            abort(404)
        variant = request.args.get("variant", "A").upper()
        if variant not in {"A", "B", "C"}:
            abort(400, description="Unknown prototype variant.")
        return render_template(
            "external_intelligence_prototype.html",
            variant=variant,
            variants={"A": "Evidence lanes", "B": "Command map", "C": "Review flow"},
        )

    @app.route("/intelligence")
    def external_intelligence_review():
        data_path = os.path.join(app.config["DATA_DIR"], "it_changes.json")
        with open(data_path, encoding="utf-8") as data_file:
            changes = [ITChange.from_dict(item) for item in json.load(data_file)]

        change_ticket = request.args.get("change_ticket", "")
        cve = request.args.get("cve", "").strip().upper()
        question = request.args.get("question", "affected")
        if question not in REVIEW_QUESTIONS:
            question = "affected"
        review_submitted = "change_ticket" in request.args or "cve" in request.args

        if review_submitted and not re.fullmatch(r"CVE-\d{4}-\d{4,7}", cve):
            return (
                render_template(
                    "external_intelligence_error.html",
                    heading="Check the CVE Identifier",
                    message="Use a value like CVE-2024-3400.",
                ),
                400,
            )

        selected_change = next(
            (change for change in changes if change.change_ticket == change_ticket),
            None,
        )
        if review_submitted and selected_change is None:
            return (
                render_template(
                    "external_intelligence_error.html",
                    heading="IT Change not found",
                    message="Choose an IT Change from the locally stored list.",
                ),
                404,
            )

        evidence = None
        if review_submitted:
            try:
                evidence = NvdService(
                    app.config.get("NVD_API_KEY"), app.config.get("NVD_API_URL")
                ).get_cve(cve)
            except NvdConfigurationError:
                return render_template(
                    "external_intelligence_error.html",
                    heading="NVD API key is not configured",
                    message="An operator cannot acquire NVD evidence until the application is configured.",
                    selected_change=selected_change,
                    cve=cve,
                ), 503
            except NvdNotFoundError:
                return render_template(
                    "external_intelligence_error.html",
                    heading="No NVD record found",
                    message="NVD did not return a record for this CVE Identifier.",
                    selected_change=selected_change,
                    cve=cve,
                ), 404
            except NvdRateLimitError:
                return render_template(
                    "external_intelligence_error.html",
                    heading="NVD rate limit reached",
                    message="NVD asked the application to try again later.",
                    selected_change=selected_change,
                    cve=cve,
                ), 429
            except NvdSourceError:
                return render_template(
                    "external_intelligence_error.html",
                    heading="NVD source unavailable",
                    message="The application could not acquire NVD evidence right now. Please try again later.",
                    selected_change=selected_change,
                    cve=cve,
                ), 502

        kev_evidence = None
        cisa_available = True
        if evidence:
            try:
                kev_evidence = CisaKevService(app.config.get("CISA_KEV_URL")).get_cve(cve)
            except CisaKevSourceError:
                cisa_available = False
                return (
                    render_template(
                        "external_intelligence.html",
                        changes=changes,
                        selected_change=selected_change,
                        cve=cve,
                        question=question,
                        evidence=evidence,
                        kev_evidence=None,
                        cisa_available=cisa_available,
                        cisa_error="The CISA KEV catalog could not be retrieved or parsed. CISA listing status cannot be determined.",
                    ),
                    503,
                )

        return render_template(
            "external_intelligence.html",
            changes=changes,
            selected_change=selected_change,
            cve=cve,
            question=question,
            evidence=evidence,
            kev_evidence=kev_evidence,
            cisa_available=cisa_available,
        )

    @app.route("/intelligence/discover")
    def discover_vulnerabilities():
        data_path = os.path.join(app.config["DATA_DIR"], "it_changes.json")
        with open(data_path, encoding="utf-8") as data_file:
            changes = [ITChange.from_dict(item) for item in json.load(data_file)]
        change_ticket = request.args.get("change_ticket", "")
        vendor = request.args.get("vendor", "").strip()
        product = request.args.get("product", "").strip()
        version = request.args.get("version", "").strip()
        selected_change = next((change for change in changes if change.change_ticket == change_ticket), None)
        if selected_change is None:
            abort(404, description="Choose an IT Change before searching.")
        if not vendor or not product:
            return render_template("external_intelligence.html", changes=changes, selected_change=selected_change, cve="", discovery_error="Enter both a vendor and product to search NVD.", vendor=vendor, product=product, version=version), 400
        try:
            discovery_results = NvdService(app.config.get("NVD_API_KEY"), app.config.get("NVD_API_URL")).search(vendor, product, version)
        except NvdConfigurationError:
            return render_template("external_intelligence.html", changes=changes, selected_change=selected_change, cve="", discovery_error="NVD discovery needs an API key. You can still use a known CVE when the key is configured.", vendor=vendor, product=product, version=version), 503
        except NvdNotFoundError:
            discovery_results = []
        except NvdRateLimitError:
            return render_template("external_intelligence.html", changes=changes, selected_change=selected_change, cve="", discovery_error="NVD discovery is rate-limited. Try again later or use a known CVE.", vendor=vendor, product=product, version=version), 429
        except NvdSourceError:
            return render_template("external_intelligence.html", changes=changes, selected_change=selected_change, cve="", discovery_error="NVD discovery is temporarily unavailable. You can retry or use a known CVE.", vendor=vendor, product=product, version=version), 502
        return render_template("external_intelligence.html", changes=changes, selected_change=selected_change, cve="", discovery_results=discovery_results, vendor=vendor, product=product, version=version, discovery_terms=" ".join(part for part in (vendor, product, version) if part))
