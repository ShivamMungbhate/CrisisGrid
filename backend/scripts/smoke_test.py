"""Quick smoke test verifying DB initialization, demo seeding, and AI triage engine."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.database import get_db, init_db
from app.db.seed import seed_demo_data


def main() -> None:
    init_db()
    res = seed_demo_data(force_reset=True)
    print("SEED RESULT:", res)
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT i.tracking_code, i.final_priority, a.predicted_category,
                   a.category_confidence, a.priority_score, a.potential_duplicates_json, a.similarity_engine
            FROM incidents i
            JOIN incident_ai_analysis a ON a.incident_id = i.id
            ORDER BY i.tracking_code
            """
        ).fetchall()
        for r in rows:
            dups = json.loads(r["potential_duplicates_json"] or "[]")
            dup_str = f"DUP->{dups[0]['tracking_code']} ({dups[0]['combined_score']})" if dups else ""
            print(
                f"{r['tracking_code']} | prio={r['final_priority']:8s} ({r['priority_score']:4.1f}) "
                f"| ai={r['predicted_category']:22s} ({r['category_confidence']:.2f}) {dup_str}"
            )
        print("ENGINE:", rows[0]["similarity_engine"] if rows else "none")
        print("TEAMS:", conn.execute("SELECT COUNT(*) FROM rescue_teams").fetchone()[0])
        print("SHELTERS:", conn.execute("SELECT COUNT(*) FROM shelters").fetchone()[0])
        print("RESOURCES:", conn.execute("SELECT COUNT(*) FROM shelter_resources").fetchone()[0])
        print("LOW STOCK:", conn.execute("SELECT COUNT(*) FROM shelter_resources WHERE is_low_stock = 1").fetchone()[0])
        print("HOTSPOTS:", conn.execute("SELECT COUNT(*) FROM disaster_hotspots").fetchone()[0])
        print("SAT OBS:", conn.execute("SELECT COUNT(*) FROM satellite_observations").fetchone()[0])


if __name__ == "__main__":
    main()
