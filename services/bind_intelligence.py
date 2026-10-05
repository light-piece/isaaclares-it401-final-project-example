"""Acquire review-scoped previews and retain only Operator-selected evidence."""
from dataclasses import asdict
import re
import secrets

from models import AuditEvent, EvidenceArtifact, IntelligenceDiscovery, utc_now
from services.cisa_kev_service import CisaKevError
from services.nvd_service import NvdConfigurationError, NvdError, NvdRateLimitError


GUIDANCE = (
    "Continue the deterministic review using the inspected configuration and DNS "
    "observations. External Intelligence is optional and does not establish local exposure."
)
DISCLAIMER = "Possible context, not proof that the Affected System is vulnerable."


def detected_product(review):
    """Derive context only from the retained inspection, never browser input."""
    state = review.workflow_state
    for artifact in state.get("evidence", []):
        if artifact.get("name") == "Detected product/version":
            match = re.fullmatch(r"BIND ([0-9]+(?:\.[0-9]+){2}(?:[a-z][0-9]+)?) \(simulated fixture\)", artifact.get("observed", ""))
            if match:
                return {
                    "vendor": "ISC", "product": "BIND", "version": match[1],
                    "provenance": artifact["provenance"],
                    "inspected_at": artifact["captured_at"],
                    "inspection_id": state["nonce"],
                }
    return None


def _event(review, event_type, message):
    review.audit_events.append(AuditEvent(event_type=event_type, message=message))


def discover(review, nvd):
    context = detected_product(review)
    if context is None:
        raise ValueError("Inspect the BIND Affected System before discovering External Intelligence.")
    retry = review.intelligence_discovery is not None
    _event(review, "intelligence-retry" if retry else "intelligence-search", "Retry External Intelligence acquisition." if retry else "External Intelligence acquisition requested.")
    scope = "exact-version"
    candidates = []
    try:
        results = nvd.discover_bind(context["version"])
        if not results:
            _event(review, "intelligence-empty", "NVD exact-version search returned no candidates; this does not establish safety.")
            _event(review, "intelligence-broadened", "NVD search broadened to ISC BIND; version applicability remains unconfirmed.")
            scope = "product-only"
            results = nvd.discover_bind()
        for result in results:
            source_data = {key: value[:4000] for key, value in asdict(result).items()}
            candidates.append({
                "external_identifier": result.cve_id,
                "source_data": source_data,
                "match_scope": scope,
                "reason": (
                    f'NVD returned this candidate for ISC BIND {context["version"]} using exact-version applicability criteria. Local configuration still needs review.'
                    if scope == "exact-version" else
                    "NVD returned this broader ISC BIND product candidate; version applicability remains unconfirmed."
                ),
            })
        message = f"Previewing {len(candidates)} NVD candidates (maximum 10; not an exhaustive assessment)."
        if scope == "product-only":
            message += " Exact-version search missed; showing broader product-only candidates."
        if not candidates:
            message = "No NVD candidates found. No match does not establish safety."
            _event(review, "intelligence-empty", message)
        else:
            _event(review, "intelligence-preview", message + " No Evidence Artifacts saved yet.")
    except NvdError as error:
        if isinstance(error, NvdConfigurationError):
            message = "NVD is unavailable: configure NVD_API_KEY, then retry."
        elif isinstance(error, NvdRateLimitError):
            message = "NVD is rate-limited. Wait before retrying."
        else:
            message = "NVD is unavailable. Retry when the source recovers."
        _event(review, "intelligence-failed", message)
    preview = review.intelligence_discovery
    if preview is None:
        preview = IntelligenceDiscovery()
        review.intelligence_discovery = preview
    preview.token = secrets.token_urlsafe(24)
    preview.query_context = context
    preview.candidates = candidates
    preview.message = message
    preview.created_at = utc_now()


def retain(review, token, identifiers, kev):
    preview = review.intelligence_discovery
    if preview is None or not secrets.compare_digest(preview.token, token or ""):
        raise ValueError("This preview is stale. Find related vulnerabilities again.")
    if preview.query_context != detected_product(review):
        raise ValueError("The inspection changed. Find related vulnerabilities again.")
    selected = set(identifiers)
    available = {candidate["external_identifier"]: candidate for candidate in preview.candidates}
    if not selected or not selected.issubset(available):
        raise ValueError("Select one or more candidates from the current preview.")
    for identifier in sorted(selected):
        candidate = available[identifier]
        data = dict(candidate["source_data"])
        artifact = next((item for item in review.evidence_artifacts if item.source == "NVD" and item.external_identifier == identifier), None)
        if artifact is not None:
            _event(review, "intelligence-kev-retry", f"Retry CISA KEV acquisition for {identifier}.")
        try:
            enrichment = kev.get_cve(identifier)
            if enrichment and enrichment.cve_id == identifier:
                data["kev"] = {key: str(value)[:4000] for key, value in asdict(enrichment).items()}
                data["kev_status"] = "Exact CISA KEV match: known exploitation is context, not proof of local exposure."
                _event(review, "intelligence-kev-match", f"Exact CISA KEV match for {identifier}.")
            else:
                data["kev_status"] = "No exact CISA KEV match in the queried snapshot; this does not establish safety."
                _event(review, "intelligence-kev-empty", f"No exact CISA KEV match for {identifier}; this does not establish safety.")
        except CisaKevError:
            data["kev_status"] = "CISA KEV unavailable; status unknown. Retry saving this selection to retry CISA."
            _event(review, "intelligence-kev-failed", f"CISA KEV unavailable for {identifier}; NVD evidence remains usable.")
        if artifact is None:
            artifact = EvidenceArtifact(
                title=f"{identifier} · ISC BIND", description=data["description"],
                source="NVD", external_identifier=identifier,
            )
            review.evidence_artifacts.append(artifact)
        # Title, description, notes, and creation time belong to the Operator.
        artifact.source_url = data["source_url"]
        artifact.retrieved_at = data["retrieved_at"]
        artifact.source_data = data
        artifact.query_context = dict(preview.query_context)
        artifact.match_scope = candidate["match_scope"]
        _event(review, "intelligence-retained", f"Operator retained or refreshed NVD {identifier} ({candidate['match_scope']}).")
