"""Run a disposable CRUD smoke check against the configured CI-Keys MySQL database.

The check uses the real Flask routes and creates exactly one uniquely named review.
It never drops tables, truncates data, or deletes anything except the review it
created. Set ``DATABASE_URL`` as documented before running this script.
"""

from __future__ import annotations

import os
from pathlib import Path
import sys
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import create_app


def _require_mysql_url():
    database_url = os.environ.get("DATABASE_URL", "").strip()
    if not database_url.startswith(("mysql://", "mysql+pymysql://")):
        raise SystemExit(
            "DATABASE_URL must be a CI-Keys MySQL URI (mysql:// or mysql+pymysql://)."
        )


def _run_cli(app, *args):
    result = app.test_cli_runner().invoke(args=list(args))
    if result.exit_code:
        raise RuntimeError(result.output or f"flask {' '.join(args)} failed")


def main():
    _require_mysql_url()
    title = f"A3 disposable smoke review {uuid4()}"
    description = "Disposable CRUD verification record; safe to remove after the smoke check."
    review_url = None
    app = create_app("development")

    _run_cli(app, "init-db")
    _run_cli(app, "seed-bind-scenario")

    try:
        create_client = app.test_client()
        created = create_client.post(
            "/reviews/new",
            data={
                "title": title,
                "description": description,
                "scenario": "bind-unrestricted-recursion",
            },
            follow_redirects=False,
        )
        if created.status_code != 303:
            raise RuntimeError(f"create failed with HTTP {created.status_code}")
        review_url = created.headers["Location"]
        review_id = review_url.rsplit("/", 1)[-1]

        restarted = create_app("development").test_client()
        detail = restarted.get(review_url)
        if detail.status_code != 200 or title.encode() not in detail.data:
            raise RuntimeError("separate application instance could not read the review")

        updated = restarted.post(
            f"{review_url}/edit",
            data={
                "title": f"{title} updated",
                "description": description,
                "operator_notes": "Updated by the disposable A3 smoke check.",
            },
            follow_redirects=False,
        )
        if updated.status_code != 303:
            raise RuntimeError(f"update failed with HTTP {updated.status_code}")

        verified = create_app("development").test_client().get(review_url)
        if verified.status_code != 200 or b"updated" not in verified.data:
            raise RuntimeError("separate application instance could not read the update")

        removed = restarted.post(f"{review_url}/delete", follow_redirects=False)
        if removed.status_code != 303:
            raise RuntimeError(f"delete failed with HTTP {removed.status_code}")
        review_url = None
        print(f"A3 MySQL smoke check passed for disposable review {review_id}.")
    finally:
        if review_url:
            app.test_client().post(f"{review_url}/delete", follow_redirects=False)


if __name__ == "__main__":
    main()
