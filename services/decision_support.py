"""Deterministic, evidence-grounded next-step comparisons for A5 summaries."""

from models import DecisionSupportRecord


def _text(value):
    return value.strip() if isinstance(value, str) else ""


def _evidence(summary, concepts):
    output = summary.output
    mapping = summary.source_mapping
    if not isinstance(output, dict) or not isinstance(mapping, dict):
        return []

    claims = []
    takeaways = output.get("key_takeaways", [])
    if not isinstance(takeaways, list):
        takeaways = []
    for takeaway in takeaways:
        if isinstance(takeaway, dict) and takeaway.get("concept") in concepts:
            claims.append((takeaway, takeaway.get("concept")))
    for concept in concepts:
        section = output.get(concept, {})
        if isinstance(section, dict):
            section_claims = section.get("claims", [])
            if isinstance(section_claims, list):
                claims.extend((claim, concept) for claim in section_claims if isinstance(claim, dict))
    items, seen = [], set()
    for claim, concept in claims:
        if not isinstance(claim, dict):
            continue
        for cite in claim.get("citations", []):
            if not isinstance(cite, dict):
                continue
            handle, field, excerpt = cite.get("source"), cite.get("field"), cite.get("excerpt")
            source = mapping.get(handle)
            if not isinstance(source, dict) or not all(isinstance(v, str) and v.strip() for v in (field, excerpt)):
                continue
            identity = (handle, field, excerpt)
            if identity in seen:
                continue
            seen.add(identity)
            items.append({
                "source": handle,
                "title": source.get("title") or "Retained evidence",
                "field": field,
                "excerpt": excerpt,
                "url": source.get("url"),
                "source_type": source.get("source_type") or "Retained evidence",
                "relationship": f"Direct summary evidence for {concept.replace('_', ' ')}.",
            })
            if len(items) == 4:
                return items
    if not items:
        overview = output.get("overview", {})
        if isinstance(overview, dict):
            citations = overview.get("citations", [])
            if not isinstance(citations, list):
                citations = []
            for cite in citations:
                if not isinstance(cite, dict):
                    continue
                handle, field, excerpt = cite.get("source"), cite.get("field"), cite.get("excerpt")
                source = mapping.get(handle)
                if not isinstance(source, dict) or not all(isinstance(v, str) and v.strip() for v in (field, excerpt)):
                    continue
                items.append({
                    "source": handle,
                    "title": source.get("title") or "Retained evidence",
                    "field": field,
                    "excerpt": excerpt,
                    "url": source.get("url"),
                    "source_type": source.get("source_type") or "Retained evidence",
                    "relationship": "Context only; no concept-specific summary claim supports this Brief question.",
                })
                if len(items) == 4:
                    break
    return items


def _confidence(summary, evidence, concepts):
    output = summary.output
    direct = [item for item in evidence if item["relationship"].startswith("Direct")]
    if not direct:
        return "Low", "No concept-specific claim supports this Brief question; only general incident context is available. Local applicability remains unknown."
    handles = {item["source"] for item in direct}
    scope_limited = any(
        isinstance(output.get(concept), dict)
        and bool(_text(output[concept].get("limitations")))
        for concept in concepts
    )
    if len(handles) >= 2 and not scope_limited:
        return "High", "Multiple retained sources directly support this question without a stated relevant limitation. Local applicability remains unknown."
    return "Medium", "A concept-specific citation supports this question, with one source or a stated relevant limitation. Local applicability remains unknown."


def build_decision_support(brief, summary):
    """Return a comparison only when the current A5 result has cited evidence."""
    fields = (
        ("primary", "Investigation Brief next check", _text(brief.next_checks),
         "The next check recorded in the completed Investigation Brief.",
         ("incident_mechanism", "supporting_guidance")),
        ("uncertainty", "Remaining uncertainty", _text(brief.uncertainty),
         "The uncertainty recorded in the completed Investigation Brief.",
         ("evidence_gaps", "scope_differences")),
        ("missing_control", "Missing-control question", _text(brief.missing_control),
         "The control question recorded in the completed Investigation Brief.",
         ("supporting_guidance", "incident_mechanism")),
    )
    options = []
    for option_id, title, detail, basis, concepts in fields:
        if not detail:
            continue
        evidence = _evidence(summary, concepts)
        if not evidence:
            continue
        confidence, confidence_reason = _confidence(summary, evidence, concepts)
        options.append({
            "id": option_id,
            "title": title,
            "detail": detail,
            "basis": basis,
            "gap": title,
            "confidence": confidence,
            "confidence_reason": confidence_reason,
            "evidence_concepts": list(concepts),
            "evidence": evidence,
        })
    if len(options) < 2 or options[0]["id"] != "primary":
        return None
    return {
        "primary": options[0],
        "alternatives": options[1:],
        "options": options,
        "selection_method": "The completed Brief's next check is primary; remaining uncertainty and missing-control questions become alternatives when present.",
        "limitation": "These steps support review only. Historical evidence does not establish local applicability, and this interface does not approve an IT Change.",
    }


def save_decision(run_id, brief_id, summary, package, form):
    """Validate a human response against the exact options shown, then persist it."""
    decision = form.get("decision", "")
    selected = form.get("selected_option", "")
    available = {option["id"] for option in package["options"]}
    if decision not in ("accept", "reject", "select_alternative"):
        raise ValueError("Choose whether to accept, reject, or select an alternative.")
    if decision == "reject":
        selected_option = None
    else:
        if decision == "accept":
            selected_option = "primary"
        else:
            if selected not in available:
                raise ValueError("Select one of the displayed review steps.")
            if selected == "primary":
                raise ValueError("Choose an alternative, or accept the primary step.")
            selected_option = selected
    try:
        rating = int(form.get("usefulness_rating", ""))
    except (TypeError, ValueError):
        rating = 0
    if rating not in range(1, 6):
        raise ValueError("Rate usefulness from 1 to 5.")
    comment = form.get("comment", "").strip()
    if len(comment) > 2000:
        raise ValueError("Comments must be 2,000 characters or fewer.")
    record = DecisionSupportRecord(
        run_id=run_id,
        brief_id=brief_id,
        summary_id=summary.id,
        decision=decision,
        selected_option=selected_option,
        recommendation_snapshot=package,
        displayed_confidence=package["primary"]["confidence"],
        usefulness_rating=rating,
        comment=comment,
    )
    from extensions import db

    db.session.add(record)
    db.session.commit()
    return record


def recent_decisions(run_id, brief_id, summary_id):
    from extensions import db

    return db.session.scalars(
        db.select(DecisionSupportRecord)
        .filter_by(run_id=run_id, brief_id=brief_id, summary_id=summary_id)
        .order_by(DecisionSupportRecord.created_at.desc(), DecisionSupportRecord.id.desc())
        .limit(10)
    ).all()
