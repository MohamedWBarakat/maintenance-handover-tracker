"""Run: python app.py --port 8766"""

import argparse
from handover.overview import expand, dashboard
from handover.accounts import accounts
import csv
from io import StringIO
import json
from pathlib import Path
import re

from handover.rules import DEMO_CLOCK, FIELDS
from handover.store import ConflictError, Store
from localweb import ApiError, Response, run

ROOT = Path(__file__).resolve().parent


def create_application(db_path=None, large=False):
    seed = json.loads((ROOT / "data/demo_records.json").read_text())
    if large:
        seed = seed + list(expand(seed))
    store = Store(db_path or ROOT / "instance/handover.sqlite3", seed)

    def application(method, path, query, payload, principal=None):
        if principal and method == "POST":
            if principal == "employee" and (
                path == "/api/import/commit"
                or (
                    path.startswith("/api/orders/")
                    and (
                        not isinstance(payload.get("patch"), dict)
                        or set(payload["patch"]) - {"note", "owner", "evidence"}
                    )
                )
            ):
                raise ApiError(
                    "Supervisor required for imports or workflow changes.", 403
                )
            payload = {**payload, "actor": principal}

        clock = query.get("as_of", [DEMO_CLOCK])[0]
        if method == "GET" and path == "/api/health":
            return {"status": "ok", "project": "Maintenance Handover Desk"}
        if method == "GET" and path == "/api/snapshot":
            return {
                **store.snapshot(clock),
                "dashboard": dashboard(store, clock),
                "principal": principal,
            }
        if method == "GET" and path == "/api/history":
            return {"events": store.history(query.get("id", [None])[0])}
        if method == "GET" and path == "/api/import/example":
            return Response(
                (ROOT / "data/import_example.csv").read_bytes(),
                "text/csv; charset=utf-8",
                headers={
                    "Content-Disposition": 'attachment; filename="import_example.csv"'
                },
            )
        match = re.fullmatch(r"/api/orders/(WO-[A-Z0-9-]{1,20})", path)
        if method == "POST" and match:
            try:
                return store.update(
                    match.group(1),
                    payload.get("patch", {}),
                    payload.get("expected_version"),
                    payload.get("actor", ""),
                    payload.get("change_note", ""),
                    payload.get("as_of", DEMO_CLOCK),
                )
            except ConflictError as exc:
                raise ApiError(str(exc), 409) from exc
        if method == "POST" and path == "/api/import/preview":
            text = payload.get("csv")
            if not isinstance(text, str) or not text.strip():
                raise ApiError("Choose a non-empty work-record CSV.")
            return store.preview_import(text)
        if method == "POST" and path == "/api/import/commit":
            text = payload.get("csv")
            if not isinstance(text, str):
                raise ApiError("CSV text is required.")
            return store.commit_import(
                text,
                payload.get("sha256"),
                payload.get("actor", ""),
                payload.get("as_of", DEMO_CLOCK),
            )
        if method == "GET" and path == "/api/export":
            if query.get("format", ["csv"])[0] == "markdown":
                return Response(
                    store.handover(clock).encode(),
                    "text/markdown; charset=utf-8",
                    headers={
                        "Content-Disposition": 'attachment; filename="maintenance-handover.md"'
                    },
                )
            stream = StringIO(newline="")
            names = list(FIELDS) + ["updated_at", "version", "attention_flags"]
            writer = csv.DictWriter(stream, fieldnames=names)
            writer.writeheader()
            for item in store.snapshot(clock)["orders"]:
                row = {name: item[name] for name in names if name != "attention_flags"}
                row["attention_flags"] = "; ".join(f["title"] for f in item["flags"])
                # Text beginning with a formula marker must remain text in spreadsheet viewers.
                row = {
                    key: (
                        "'" + value
                        if isinstance(value, str)
                        and value.lstrip().startswith(("=", "+", "-", "@"))
                        else value
                    )
                    for key, value in row.items()
                }
                writer.writerow(row)
            return Response(
                stream.getvalue().encode(),
                "text/csv; charset=utf-8",
                headers={
                    "Content-Disposition": 'attachment; filename="maintenance-records.csv"'
                },
            )
        raise ApiError("Route not found.", 404)

    return application


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Review work records and produce an evidence-based shift handover"
    )
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--db", type=Path, default=None)
    parser.add_argument(
        "--large",
        action="store_true",
        help="Add 300 simulated orders when creating a fresh database",
    )
    options = parser.parse_args()
    run(
        create_application(options.db, options.large),
        ROOT / "web",
        options.port,
        accounts(),
    )
