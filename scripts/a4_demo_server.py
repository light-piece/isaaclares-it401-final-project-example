"""Serve the configured MySQL app plus a fixed-query telemetry evidence page.

The extra route exists only in this local documentation server. It excludes
arbitrary search history and never displays database connection information.
Run scripts/a4_verify.py first to initialize the labeled demonstration corpus.
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from flask import render_template_string

from app import create_app
from extensions import db
from models import SearchTelemetry
from scripts.a4_verify import QUERIES

app = create_app("production")


@app.get("/a4-demo/telemetry")
def telemetry_evidence():
    records = db.session.scalars(db.select(SearchTelemetry)
        .where(SearchTelemetry.event_type == "search", SearchTelemetry.original_query.in_([item[0] for item in QUERIES]))
        .order_by(SearchTelemetry.id.desc()).limit(10)).all()
    return render_template_string('''{% extends 'workspace_base.html' %}{% block content %}
    <section class="bind-workflow"><header class="bind-hero search-heading"><p class="eyebrow">A4 · MySQL evidence</p>
    <h1>Persisted Search Telemetry</h1><p>Read directly from the MySQL search_telemetry table. Fixed rubric demonstration queries only; this evidence page is available only in the local documentation server.</p></header>
    <section class="workflow-panel" style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;text-align:left">
    <thead><tr>{% for heading in ['ID','Original query','Normalized query','UTC timestamp','Results','Page','Sort','No results'] %}<th style="padding:12px;border-bottom:1px solid #70e8f2">{{ heading }}</th>{% endfor %}</tr></thead>
    <tbody>{% for record in records %}<tr>{% for value in [record.id,record.original_query,record.normalized_query,record.created_at.strftime('%Y-%m-%d %H:%M:%S'),record.result_count,record.page,record.sort,record.no_results] %}<td style="padding:12px;border-bottom:1px solid #365875">{{ value }}</td>{% endfor %}</tr>{% endfor %}</tbody></table>
    </section></section>{% endblock %}''', records=records)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5067, debug=False)
