import json
import os
import re

from flask import abort, redirect, render_template, request, session, url_for

from models import ITChange
from services.bind_remediation_workflow import (
    APPLY_COMMAND,
    RECURSION_COMMAND,
    RESOLUTION_COMMAND,
    RESTORE_COMMAND,
    ROLLBACK_COMMAND,
    BindRemediationWorkflow,
    DeterministicAnsibleExecutionAdapter,
    DeterministicDnsVerificationAdapter,
    DeterministicLabInspectionAdapter,
    WorkflowError,
)
from services.cisa_kev_service import CisaKevService, CisaKevSourceError
from services.nvd_service import (
    NvdConfigurationError,
    NvdNotFoundError,
    NvdRateLimitError,
    NvdService,
    NvdSourceError,
)


RISK_RANK = {"High": 0, "Medium": 1, "Low": 2}
CHANGE_TYPES = ("Firewall", "DNS", "Access", "Patching", "Deployment", "Server Config")
REVIEW_QUESTIONS = ("affected", "serious", "action")


def register_routes(app):
    app.extensions["bind_remediation_workflow"] = BindRemediationWorkflow(
        inspection=DeterministicLabInspectionAdapter(),
        ansible=DeterministicAnsibleExecutionAdapter(),
        verification=DeterministicDnsVerificationAdapter(
            lambda: app.config.get("BIND_VERIFICATION_OUTCOMES", {})
        ),
    )

    def render_bind_workflow(state, error=None, status_code=200, form_values=None):
        return (
            render_template(
                "bind_remediation.html",
                workflow=state,
                error=error,
                form_values=form_values or {},
                apply_command=APPLY_COMMAND,
                rollback_command=ROLLBACK_COMMAND,
                resolution_command=RESOLUTION_COMMAND,
                recursion_command=RECURSION_COMMAND,
                restore_command=RESTORE_COMMAND,
            ),
            status_code,
        )

    @app.route("/")
    def index():
        return render_template("index.html")

    @app.route("/explore")
    def explore():
        data_path = os.path.join(app.config["DATA_DIR"], "it_changes.json")
        with open(data_path, encoding="utf-8") as data_file:
            changes = [ITChange.from_dict(item) for item in json.load(data_file)]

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
        state = session.get("bind_remediation") or workflow.initial_state()
        return render_bind_workflow(state)

    @app.post("/bind-remediation/actions")
    def bind_remediation_action():
        workflow = app.extensions["bind_remediation_workflow"]
        state = session.get("bind_remediation") or workflow.initial_state()
        try:
            state = workflow.transition(
                state, request.form.get("action", ""), request.form
            )
        except WorkflowError as exc:
            return render_bind_workflow(
                state,
                error=exc.message,
                status_code=exc.status_code,
                form_values=request.form,
            )
        session["bind_remediation"] = state
        session.modified = True
        return redirect(url_for("bind_remediation"))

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
