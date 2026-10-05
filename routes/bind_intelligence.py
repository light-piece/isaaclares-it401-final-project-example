import secrets

from flask import abort, redirect, render_template, request, session, url_for
from sqlalchemy.exc import SQLAlchemyError

from extensions import db
from models import ChangeRiskReview
from services.bind_intelligence import DISCLAIMER, GUIDANCE, detected_product, discover, retain
from services.cisa_kev_service import CisaKevService
from services.nvd_service import NvdService


def register_intelligence_routes(app):
    @app.route("/reviews/<review_id>/intelligence", methods=("GET", "POST"))
    def bind_intelligence(review_id):
        statement = db.select(ChangeRiskReview).where(ChangeRiskReview.id == review_id)
        if request.method == "POST":
            statement = statement.with_for_update()
        review = db.session.scalar(statement)
        if review is None:
            abort(404)
        if "intelligence_csrf" not in session:
            session["intelligence_csrf"] = secrets.token_urlsafe(24)
        error = None
        status = 200
        if request.method == "POST":
            if not secrets.compare_digest(session["intelligence_csrf"], request.form.get("csrf_token", "")):
                abort(400, description="Reload the review before submitting this action.")
            try:
                operation = request.form.get("operation")
                if operation == "discover":
                    discover(review, NvdService(app.config.get("NVD_API_KEY"), app.config.get("NVD_API_URL")))
                elif operation == "retain":
                    retain(review, request.form.get("preview_token"), request.form.getlist("candidate"), CisaKevService(app.config.get("CISA_KEV_URL")))
                else:
                    raise ValueError("Choose a discovery or retention action.")
                db.session.commit()
                return redirect(url_for("bind_intelligence", review_id=review.id), code=303)
            except ValueError as exc:
                db.session.rollback()
                error, status = str(exc), 422
            except SQLAlchemyError:
                db.session.rollback()
                error, status = "The saved review could not be changed. Your previous data is still available; please try again.", 503
        context = detected_product(review)
        preview = review.intelligence_discovery
        if preview and preview.query_context != context:
            preview = None
        return render_template(
            "bind_intelligence.html", review=review, context=context, preview=preview,
            csrf_token=session["intelligence_csrf"], error=error,
            guidance=GUIDANCE, disclaimer=DISCLAIMER,
        ), status
