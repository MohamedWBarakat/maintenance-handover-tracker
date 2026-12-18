"""Operational rollups and an optional enlarged, deterministic local fixture."""

from datetime import timedelta
from .rules import DEMO_CLOCK, timestamp


def expand(seed):
    clock = timestamp(DEMO_CLOCK)
    for i in range(300):
        row = dict(seed[i % 15])
        row.update(
            id=f"WO-D{i:04}",
            owner=["Day crew", "Stores", "Facilities", "Night crew", ""][i % 5],
            updated_at=(clock - timedelta(hours=(17 * i) % 720)).isoformat(),
            due_at=(clock + timedelta(hours=(13 * i) % 720 - 480)).isoformat(),
        )
        if row["status"] == "Closed":
            row.update(evidence=f"DEMO-{i}", owner="Facilities")
        yield row


def dashboard(store, as_of):
    with store.connect() as db:
        db.executescript("""
        CREATE TEMP VIEW latest AS
          SELECT order_id,actor,row_number() OVER (PARTITION BY order_id ORDER BY sequence DESC) AS rn
          FROM events;
        CREATE TEMP VIEW workload AS
          SELECT o.*,l.actor FROM orders o LEFT JOIN latest l ON o.id=l.order_id AND l.rn=1;
        """)
        sites = [
            dict(r)
            for r in db.execute(
                """SELECT site, count(*) AS total,
            SUM(status!='Closed') AS unresolved,
            SUM(status!='Closed' AND julianday(due_at)<julianday(?)) AS overdue,
            SUM(status='Blocked') AS blocked, count(distinct actor) AS reviewers
            FROM workload GROUP BY site ORDER BY overdue DESC,site""",
                (timestamp(as_of).isoformat(),),
            )
        ]
        closures = [
            dict(r)
            for r in db.execute(
                """SELECT date(updated_at) AS day,count(*) AS total
            FROM workload WHERE status='Closed' AND julianday(updated_at)<=julianday(?)
            GROUP BY day ORDER BY day""",
                (timestamp(as_of).isoformat(),),
            )
        ]
    return dict(sites=sites, closures=closures)
