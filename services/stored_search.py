"""Parameterized SQL retrieval: filter, rank, and paginate before hydration."""
from sqlalchemy import Integer, String, case, cast, func, literal, or_, union_all

from extensions import db
from models import ChangeRiskReview, IncidentCase


def literal_pattern(value):
    """Treat SQL LIKE wildcard characters in a query as ordinary characters."""
    escaped = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def matches(column, term):
    return column.ilike(literal_pattern(term), escape="\\")


def score_for(model, normalized):
    if not normalized:
        return literal(0)
    terms = normalized.split()
    title = func.lower(model.title)
    if model is ChangeRiskReview:
        description = func.lower(model.description)
        score = case((or_(*(matches(model.title, term) for term in terms)), 100), else_=0)
        for term in terms:
            occurrences = cast((func.length(description) - func.length(func.replace(description, term, ""))) / len(term), Integer)
            score += case((occurrences > 3, 3), else_=occurrences) * 10
        return case((title == normalized, 1000), else_=score)
    score = case((title == normalized, 1000), else_=0)
    for term in terms:
        for column, weight in ((model.title, 100), (model.technology, 40), (model.incident_type, 30), (model.searchable_text, 10)):
            score += case((matches(column, term), weight), else_=0)
    return score


def retrieve_records(normalized, *, source, source_type, incident_type, technology, sort, page, page_size):
    cases = db.select(
        cast(IncidentCase.id, String(36)).label("record_id"),
        literal("case").label("kind"),
        func.lower(IncidentCase.title).label("title_order"),
        func.coalesce(func.nullif(IncidentCase.published_date, "Not stated"), "").label("date_order"),
        score_for(IncidentCase, normalized).label("score"),
    ).where(IncidentCase.review_status == "accepted", IncidentCase.reviewed.is_(True))
    for term in normalized.split():
        cases = cases.where(or_(*(matches(column, term) for column in (
            IncidentCase.title, IncidentCase.searchable_text, IncidentCase.technology, IncidentCase.incident_type))))
    for column, value in ((IncidentCase.source_organization, source), (IncidentCase.source_type, source_type), (IncidentCase.incident_type, incident_type)):
        if value:
            cases = cases.where(column == value)
    if technology:
        cases = cases.where(matches(IncidentCase.technology, technology.strip()))

    statements = [cases]
    if normalized and not any((source, source_type, incident_type, technology)):
        reviews = db.select(
            ChangeRiskReview.id.label("record_id"), literal("review").label("kind"),
            func.lower(ChangeRiskReview.title).label("title_order"),
            cast(ChangeRiskReview.updated_at, String(40)).label("date_order"),
            score_for(ChangeRiskReview, normalized).label("score"),
        )
        for term in normalized.split():
            reviews = reviews.where(or_(matches(ChangeRiskReview.title, term), matches(ChangeRiskReview.description, term)))
        statements.append(reviews)
    candidates = union_all(*statements).subquery()
    total = db.session.scalar(db.select(func.count()).select_from(candidates))
    pages = max(1, (total + page_size - 1) // page_size)
    if page > pages:
        raise ValueError("That search results page does not exist.")
    order = {
        "relevance": [candidates.c.score.desc(), candidates.c.title_order],
        "newest": [candidates.c.date_order.desc(), candidates.c.title_order],
        "oldest": [candidates.c.date_order, candidates.c.title_order],
        "title": [candidates.c.title_order],
    }[sort]
    rows = db.session.execute(db.select(candidates.c.record_id, candidates.c.kind)
        .order_by(*order, candidates.c.kind, candidates.c.record_id)
        .limit(page_size).offset((page - 1) * page_size)).all()
    # Hydrate only the selected page, in two bounded queries at most.
    case_ids = [int(row.record_id) for row in rows if row.kind == "case"]
    review_ids = [row.record_id for row in rows if row.kind == "review"]
    records = {}
    if case_ids:
        records.update({("case", str(item.id)): item for item in db.session.scalars(db.select(IncidentCase).where(IncidentCase.id.in_(case_ids)))})
    if review_ids:
        records.update({("review", item.id): item for item in db.session.scalars(db.select(ChangeRiskReview).where(ChangeRiskReview.id.in_(review_ids)))})
    return [(records[(row.kind, str(row.record_id))], row.kind) for row in rows], total, pages
