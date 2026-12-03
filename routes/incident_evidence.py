"""Reviewed evidence browsing and browser-owned investigation journeys."""
from functools import wraps
from types import SimpleNamespace
from uuid import uuid4

from flask import abort, redirect, render_template, request, session, url_for
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.exceptions import HTTPException

from extensions import db
from models import EvidenceRevision, IncidentCase, InvestigationBrief, InvestigationRun
from services.evidence_summary import (
    build_context, completed_brief, fingerprint, generate_summary, saved_summaries, summary_actions,
)
from services.evidence_summary_contract import SECTIONS, SummaryError
from services.gemini_summary import GeminiSummaryProvider
from services.decision_support import (
    build_decision_support, recent_decisions, save_decision,
)
from services.evidence_catalog import CATALOG
from services.evidence_library import pending_revision, seed_reviewed_catalog, source_snapshot, store_pending
from services.incident_investigation import (
    IncidentImportError, SOURCE_OPTIONS, SOURCE_TYPE_OPTIONS, SORT_OPTIONS, TYPE_OPTIONS, pawcket,
)


def register_incident_routes(app, load_it_changes):
    def database_safe(view):
        @wraps(view)
        def recover(*args, **kwargs):
            try:
                return view(*args, **kwargs)
            except SQLAlchemyError:
                db.session.rollback()
                return render_template("evidence_error.html"), 503
        return recover

    def browser_id():
        if "investigation_browser" not in session:
            session["investigation_browser"] = str(uuid4())
        session.permanent = True
        return session["investigation_browser"]

    def owned_run(run_id):
        run = db.session.get(InvestigationRun, run_id)
        if run is None or run.browser_id != browser_id():
            abort(404)
        return run

    @app.route("/investigations/history/<run_id>/briefs/<int:brief_id>/summary", methods=("GET", "POST"))
    @database_safe
    def evidence_summary(run_id, brief_id):
        owner = browser_id()
        run, brief = completed_brief(run_id, brief_id, owner)
        error = None
        feedback_message = None
        status = 200
        if request.method == "POST" and not request.form.get("decision"):
            try:
                generate_summary(run_id, brief_id, owner, app.config, request.form.get("summary_action"))
            except SummaryError as exc:
                db.session.rollback()
                app.logger.warning("evidence_summary: generation_rejected")
                error, status = str(exc), 422
            except SQLAlchemyError:
                db.session.rollback()
                app.logger.warning("evidence_summary: persistence_failure")
                error, status = "The Evidence Summary could not be saved. No new summary was saved; try again later.", 503
            except HTTPException:
                raise
            except Exception:
                db.session.rollback()
                app.logger.warning("evidence_summary: generation_failure")
                error, status = "Evidence Summary generation failed. No new summary was saved; try again later.", 503
            else:
                return redirect(url_for("evidence_summary", run_id=run_id, brief_id=brief_id), code=303)
        # Refresh authorization and display state after a failed or stale completion.
        run, brief = completed_brief(run_id, brief_id, owner)
        digest = None
        try:
            context, mapping = build_context(run, brief, app.config)
            digest = fingerprint(context, mapping, GeminiSummaryProvider(app.config))
        except SummaryError:
            pass  # Historical saved work remains readable with unsuitable current inputs.
        saved, matches, latest_id = saved_summaries(run_id, brief_id, digest)
        actions = summary_actions(run_id, brief_id, owner, digest, latest_id, app.config)
        decision_support = build_decision_support(brief, saved) if saved and matches else None
        if request.method == "POST" and request.form.get("decision"):
            if not saved or not matches:
                error, status = "Decision feedback requires a current Evidence Summary. Historical summaries remain available for reference.", 409
            elif decision_support is None:
                error, status = "No evidence-supported comparison is available to record. Review the Evidence Summary and its source limits.", 422
            else:
                try:
                    save_decision(run_id, brief_id, saved, decision_support, request.form)
                except ValueError as exc:
                    error, status = str(exc), 422
                else:
                    feedback_message = "Your decision and usefulness rating were saved."
        decisions = recent_decisions(run_id, brief_id, saved.id) if saved and matches and decision_support else []
        return render_template("evidence_summary.html", run=run, brief=brief, saved=saved,
            matches=matches, actions=actions, error=error, sections=SECTIONS,
            decision_support=decision_support, decisions=decisions,
            feedback_message=feedback_message), status

    def activate(run):
        session["investigation_run"] = run.id
        session["investigation"] = {"case_id": run.incident_case_id, "stage": run.state["stage"]}

    def active_run():
        identifier = session.get("investigation_run")
        if not identifier:
            return None
        run = db.session.get(InvestigationRun, identifier)
        if run is None:
            session.pop("investigation_run", None)
            session.pop("investigation", None)
            return None
        if run.browser_id != browser_id():
            abort(404)
        return run

    def migrate_legacy_progress():
        legacy = session.get("investigation")
        if not legacy or session.get("investigation_run"):
            return
        case = db.session.get(IncidentCase, legacy.get("case_id"))
        if case is None or not case.reviewed:
            return
        state = dict(legacy)
        snapshot = source_snapshot(case)
        brief = db.session.get(InvestigationBrief, state.get("brief_id")) if state.get("brief_id") else None
        if brief and brief.incident_case_id == case.id:
            snapshot.update(source_organization=brief.source_organization or case.source_organization,
                source_type=brief.source_type or case.source_type, original_url=brief.source_url or case.original_url,
                published_date=brief.published_date or case.published_date,
                triggering_change=brief.triggering_change or case.triggering_change, impact=brief.impact or case.impact)
            state.update(stage="complete", risk_finding=brief.risk_finding, uncertainty=brief.uncertainty,
                preventative_control=brief.preventative_control)
        elif state.get("stage") == "complete":
            state = {"case_id": case.id, "stage": "briefing"}
        state.update(evidence_snapshot=snapshot, supporting_evidence=[])
        run = InvestigationRun(id=str(uuid4()), browser_id=browser_id(), incident_case_id=case.id, state=state)
        db.session.add(run)
        db.session.commit()
        activate(run)

    def reviewed_case(case_id, incident_only=False):
        case = db.session.get(IncidentCase, case_id)
        if case is None or not case.reviewed or case.review_status != "accepted":
            abort(404)
        if incident_only and case.source_type != "Incident Evidence":
            abort(422, description="Industry Guidance and Research support an Incident Case; start with incident evidence.")
        return case

    def new_run(case):
        migrate_legacy_progress()
        run = InvestigationRun(id=str(uuid4()), browser_id=browser_id(), incident_case_id=case.id,
            state={"case_id": case.id, "stage": "briefing", "evidence_snapshot": source_snapshot(case), "supporting_evidence": []})
        db.session.add(run)
        db.session.commit()
        activate(run)
        return run

    def save_progress(run, state):
        original = db.literal(run.state, type_=db.JSON)
        if db.engine.dialect.name == "mysql":
            # MySQL otherwise compares its JSON object with a JSON string scalar.
            original = db.cast(original, db.JSON)
        saved = db.session.execute(db.update(InvestigationRun).where(
            InvestigationRun.id == run.id, InvestigationRun.state == original)
            .values(state=state), execution_options={"synchronize_session": False})
        if saved.rowcount != 1:
            db.session.rollback()
            abort(409, description="This investigation changed in another tab. Reload it before continuing.")
        db.session.commit()
        db.session.refresh(run)
        activate(run)

    @app.route("/investigations", methods=("GET", "POST"))
    @database_safe
    def investigations():
        service = app.extensions["incident_investigation_service"]
        if request.method == "POST":
            try:
                case = service.ensure_aws_case()
                new_run(case)
            except ValueError as exc:
                abort(409, description=str(exc))
            return redirect(url_for("investigate_case", case_id=case.id), code=303)
        migrate_legacy_progress()
        state = session.get("investigation")
        case = db.session.get(IncidentCase, state["case_id"]) if state else None
        return render_template("investigations.html", case=case, state=state, pawcket_message=pawcket("briefing"))

    @app.post("/investigations/<int:case_id>/start")
    @database_safe
    def start_investigation(case_id):
        case = reviewed_case(case_id, incident_only=True)
        new_run(case)
        return redirect(url_for("investigate_case", case_id=case.id), code=303)

    @app.get("/investigations/history")
    @database_safe
    def investigation_history():
        migrate_legacy_progress()
        runs = db.session.scalars(db.select(InvestigationRun).filter_by(browser_id=browser_id())
            .order_by(InvestigationRun.updated_at.desc())).all()
        return render_template("investigation_history.html", runs=runs)

    @app.get("/investigations/history/<run_id>")
    @database_safe
    def resume_investigation(run_id):
        run = owned_run(run_id)
        activate(run)
        return redirect(url_for("investigate_case", case_id=run.incident_case_id, run_id=run.id), code=303)

    @app.get("/investigations/evidence/<int:case_id>")
    @database_safe
    def evidence_detail(case_id):
        case = reviewed_case(case_id)
        query = request.args.get("q", "")[:200]
        active = active_run()
        return render_template("evidence_detail.html", case=case, snapshot=source_snapshot(case),
            match_reason=app.extensions["incident_investigation_service"].match_reason(case, query.casefold()) if query else "",
            active_run=active.id if active and active.state["stage"] not in ("complete", "insufficient-evidence") else None, q=query)

    @app.post("/investigations/history/<run_id>/evidence")
    @database_safe
    def attach_investigation_evidence(run_id):
        run = owned_run(run_id)
        if run.state["stage"] in ("complete", "insufficient-evidence"):
            abort(409, description="Completed investigations retain their original evidence. Start a new investigation to add guidance.")
        case = reviewed_case(request.form.get("case_id", type=int))
        if case.source_type not in ("Industry Guidance", "Research"):
            abort(422, description="Attach Industry Guidance or Research as supporting evidence.")
        state = dict(run.state)
        evidence = list(state.get("supporting_evidence", []))
        if not any(item["original_url"] == case.original_url for item in evidence):
            evidence.append(source_snapshot(case))
        state["supporting_evidence"] = evidence
        save_progress(run, state)
        return redirect(url_for("investigate_case", case_id=run.incident_case_id), code=303)

    @app.route("/investigations/import", methods=("GET", "POST"))
    @database_safe
    def import_investigation():
        service = app.extensions["incident_investigation_service"]
        case = None
        error = None
        status = 200
        if request.method == "POST":
            try:
                key = request.form.get("catalog_key", "")
                if key:
                    record = next((record for record in CATALOG if record["key"] == key), None)
                    if record is None:
                        raise ValueError("Choose a supported curated source record.")
                    case = store_pending(record)
                elif request.form.get("source", "AWS").upper() == "AWS":
                    case = service.import_aws_case()
                else:
                    raise ValueError("Choose a supported curated source record.")
            except (IncidentImportError, ValueError) as exc:
                error, status = str(exc), 503
        revision = pending_revision(case) if case else None
        queue = db.session.scalars(db.select(EvidenceRevision).filter_by(review_status="pending-review")
            .order_by(EvidenceRevision.id.desc())).all()
        return render_template("investigation_import.html", case=case, revision=revision,
            snapshot=revision.payload if revision else None, catalog=CATALOG, queue=queue, error=error), status

    @app.post("/investigations/<int:case_id>/review")
    @database_safe
    def review_investigation(case_id):
        case = db.session.get(IncidentCase, case_id)
        if case is None:
            abort(404)
        revision_id = request.form.get("revision_id", type=int)
        revision = db.session.get(EvidenceRevision, revision_id) if revision_id else pending_revision(case)
        if "revision_id" in request.form and (not revision_id or revision is None):
            abort(422, description="Choose an existing pending source revision.")
        try:
            app.extensions["incident_investigation_service"].review_case(case, request.form.get("decision", ""), revision)
        except (IncidentImportError, ValueError) as exc:
            abort(422, description=str(exc))
        return redirect(url_for("import_investigation"), code=303)

    @app.get("/investigations/search")
    @database_safe
    def investigation_search():
        service = app.extensions["incident_investigation_service"]
        original_query = request.args.get("q", "")
        filters = {key: request.args.get(key, "").strip() for key in ("source", "source_type", "incident_type", "technology")}
        sort = request.args.get("sort", "relevance").strip()
        context = dict(sources=SOURCE_OPTIONS, source_types=SOURCE_TYPE_OPTIONS, types=TYPE_OPTIONS,
                       sorts=SORT_OPTIONS, values=request.args)
        try:
            seed_reviewed_catalog()
            try:
                page = int(request.args.get("page", "1"))
            except ValueError:
                raise ValueError("Page must be a positive whole number.") from None
            result = service.search(original_query, sort=sort, page=page, **filters)
        except (ValueError, TypeError) as exc:
            return render_template("investigation_search.html", search=None, message=str(exc), **context), 400
        except (SQLAlchemyError, RuntimeError):
            db.session.rollback()
            return render_template("investigation_search.html", search=None,
                message="The search could not be completed. Stored investigation data is still available; please try again.", **context), 503
        telemetry_ok = service.record_search(original_query, result.page, result.total, sort=sort, **filters)
        return render_template("investigation_search.html", search=result, telemetry_ok=telemetry_ok, **context)

    @app.route("/investigations/<int:case_id>", methods=("GET", "POST"))
    @database_safe
    def investigate_case(case_id):
        case = reviewed_case(case_id, incident_only=True)
        migrate_legacy_progress()
        run = None
        explicit_run = request.form.get("run_id") if request.method == "POST" else request.args.get("run_id")
        if explicit_run:
            run = owned_run(explicit_run)
            if run.incident_case_id != case.id:
                abort(404)
        elif session.get("investigation_run"):
            active = active_run()
            if active and active.incident_case_id == case.id:
                run = active
        if run is None:
            run = db.session.scalar(db.select(InvestigationRun).filter_by(browser_id=browser_id(), incident_case_id=case.id)
                .order_by(InvestigationRun.updated_at.desc()))
        if run is None:
            run = new_run(case)
        state = dict(run.state)
        snapshot = state["evidence_snapshot"]
        stage = state["stage"]
        activate(run)
        changes = load_it_changes(app.config["DATA_DIR"])

        def render_stage(error=None, status=200):
            message_stage = ("control" if stage in ("control", "brief-ready", "complete") else
                "lead" if stage in ("discovery", "lead-inspection") else
                "explanation" if stage == "explanation" else "finding" if stage == "insufficient-evidence" else "briefing")
            brief = db.session.get(InvestigationBrief, state.get("brief_id")) if state.get("brief_id") else None
            return render_template("investigate_case.html", case=SimpleNamespace(**{**snapshot, "id": case.id}),
                snapshot=snapshot, stage=stage, brief=brief, changes=changes, run=run,
                supporting_evidence=state.get("supporting_evidence", []),
                pawcket_message=pawcket(message_stage, weak=bool(error), snapshot=snapshot), error=error), status

        if request.method == "POST":
            action = request.form.get("action")
            if action == "finding" and request.form.get("lead_strength") == "weak" and stage in ("lead-inspection", "explanation"):
                return render_stage("A weak product match cannot become a Risk Finding.", 422)
            allowed = {"discover": "briefing", "inspect": "discovery", "explain": "lead-inspection",
                       "finding": "explanation", "control": "control", "brief": "brief-ready"}
            if action not in allowed or stage != allowed[action]:
                return render_stage("Complete the current investigation step before continuing.", 409)
            if action in ("discover", "inspect", "explain"):
                stage = {"discover": "discovery", "inspect": "lead-inspection", "explain": "explanation"}[action]
            elif action == "finding":
                strength = request.form.get("lead_strength")
                if strength == "thin":
                    stage = "insufficient-evidence"
                elif strength == "credible":
                    state["risk_finding"] = snapshot.get("risk_finding", snapshot["cause"])
                    state["uncertainty"] = request.form.get("uncertainty", "This public Incident Case does not prove the local Affected System is affected.").strip()
                    if not state["uncertainty"] or len(state["uncertainty"]) > 4000:
                        return render_stage("Describe remaining uncertainty in 1–4000 characters.", 422)
                    stage = "control"
                else:
                    return render_stage("Choose the evidence strength.", 422)
            elif action == "control":
                state["preventative_control"] = request.form.get("preventative_control", snapshot.get("preventative_control", snapshot["lesson"])).strip()
                if not state["preventative_control"] or len(state["preventative_control"]) > 4000:
                    return render_stage("Describe the preventative control in 1–4000 characters.", 422)
                stage = "brief-ready"
            elif action == "brief":
                selected = next((change for change in changes if change.change_ticket == request.form.get("change_ticket")), None)
                if selected is None:
                    return render_stage("Choose an existing proposed IT Change before creating the brief.", 422)
                brief = InvestigationBrief(incident_case_id=case.id,
                    risk_finding=state["risk_finding"], uncertainty=state["uncertainty"],
                    preventative_control=state["preventative_control"],
                    missing_control=snapshot.get("missing_control", snapshot["lesson"]),
                    next_checks=snapshot.get("next_checks", snapshot["lesson"]),
                    source_organization=snapshot["source_organization"], source_type=snapshot["source_type"],
                    source_url=snapshot["original_url"], published_date=snapshot["published_date"],
                    triggering_change=snapshot["triggering_change"], impact=snapshot["impact"],
                    change_ticket=selected.change_ticket, associated_change_title=selected.title,
                    associated_change_risk_level=selected.risk_level, associated_change_review_status=selected.review_status)
                db.session.add(brief)
                db.session.flush()
                state["brief_id"] = brief.id
                stage = "complete"
            state["stage"] = stage
            try:
                save_progress(run, state)
            except SQLAlchemyError:
                db.session.rollback()
                abort(503, description="Progress could not be saved. Your previous investigation is still available.")
            event = {"inspect": "lead-inspected", "finding": "insufficient-evidence" if stage == "insufficient-evidence" else "finding-connected", "brief": "brief-created"}.get(action)
            if event:
                app.extensions["incident_investigation_service"].record_activity(case.id, event)
            return redirect(url_for("investigate_case", case_id=case.id), code=303)
        return render_stage()
