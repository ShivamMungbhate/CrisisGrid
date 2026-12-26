"""End-to-end API & RBAC integration verification script for CrisisGrid."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

from app.main import app


def assert_ok(resp, expected=200, label=""):
    if resp.status_code != expected:
        raise AssertionError(f"[{label}] Expected {expected}, got {resp.status_code}: {resp.text[:300]}")


def main() -> None:
    with TestClient(app) as client:
        # 1. Health & demo accounts
        r = client.get("/api/v1/health")
        assert_ok(r, 200, "health")
        print("OK health:", r.json())

        # 2. Unauthenticated RBAC check
        r = client.get("/api/v1/incidents")
        assert_ok(r, 401, "unauth incidents blocked")
        print("OK RBAC: unauthenticated /incidents -> 401")

        # 3. Public citizen emergency submission (no auth!)
        r = client.post(
            "/api/v1/incidents/submit",
            data={
                "reported_category": "trapped_person",
                "title": "Test E2E family trapped on roof near Pandu ghat",
                "description": "Four people including elderly man trapped on rooftop surrounded by rising flood water requesting urgent boat rescue.",
                "location_address": "Pandu Ghat Lane 7, Guwahati",
                "district": "Kamrup Metropolitan",
                "lat": "26.1712",
                "lng": "91.6815",
                "location_source": "browser_gps",
                "people_affected": "4",
                "anyone_trapped": "true",
                "medical_required": "true",
                "food_water_required": "true",
                "reporter_name": "E2E Citizen",
                "reporter_contact": "+91-99999-00001",
            },
        )
        assert_ok(r, 201, "public submit")
        sub = r.json()
        inc_id = sub["id"]
        code = sub["tracking_code"]
        print(f"OK Public submit -> {code} | AI={sub['ai_triage_preview']['predicted_category']} / {sub['ai_triage_preview']['recommended_priority']} ({sub['ai_triage_preview']['priority_score']})")

        # 4. Public tracking strips private PII & internal notes
        r = client.get(f"/api/v1/incidents/track/{code}")
        assert_ok(r, 200, "public track")
        tracked = r.json()["incident"]
        assert "reporter_contact" not in tracked and "internal_notes" not in tracked
        print("OK Public track hides reporter_contact & internal_notes")

        # 5. Admin sign-in
        r = client.post("/api/v1/auth/login", json={"email": "admin@crisisgrid.demo", "password": "DemoAdmin#2026"})
        assert_ok(r, 200, "admin login")
        admin_h = {"Authorization": f"Bearer {r.json()['access_token']}"}
        print("OK Admin login")

        # 6. Admin verifies, overrides priority, notes, and approves team dispatch
        r = client.patch(
            f"/api/v1/incidents/{inc_id}",
            headers=admin_h,
            json={
                "status": "verified",
                "final_priority": "critical",
                "priority_override_reason": "Confirmed elderly trapped on roof",
                "internal_notes": "PRIVATE COMMAND NOTE — DO NOT EXPOSE",
            },
        )
        assert_ok(r, 200, "admin verify")

        r = client.get(f"/api/v1/incidents/track/{code}")
        assert_ok(r, 200, "re-check privacy")
        assert "PRIVATE COMMAND NOTE" not in r.text
        print("OK Internal notes strictly hidden from public tracker")

        # Assign rescue team NDRF-A1
        r = client.post(
            f"/api/v1/incidents/{inc_id}/assign",
            headers=admin_h,
            json={"team_id": "11111111-1111-4111-8111-111111111101", "dispatch_notes": "Launch motor boat from Fancy Bazar"},
        )
        assert_ok(r, 201, "admin assign team")
        assignment_id = r.json()["assignment_id"]
        print("OK Admin approved dispatch -> NDRF-A1")

        # 7. Rescue member login & RBAC
        r = client.post("/api/v1/auth/login", json={"email": "rescue@crisisgrid.demo", "password": "DemoRescue#2026"})
        assert_ok(r, 200, "rescue login")
        rescue_h = {"Authorization": f"Bearer {r.json()['access_token']}"}

        # Rescue member MUST NOT be able to dispatch teams or read audit logs
        r = client.post(
            f"/api/v1/incidents/{inc_id}/assign",
            headers=rescue_h,
            json={"team_id": "11111111-1111-4111-8111-111111111102"},
        )
        assert_ok(r, 403, "rescue cannot assign")
        r = client.get("/api/v1/audit-logs", headers=rescue_h)
        assert_ok(r, 403, "rescue cannot view audit logs")
        print("OK RBAC: rescue member blocked from admin dispatch & audit logs (403)")

        # Rescue member views & resolves assigned incident
        r = client.get("/api/v1/rescue/my-assignments", headers=rescue_h)
        assert_ok(r, 200, "rescue my assignments")
        assert any(a["id"] == assignment_id for a in r.json()["assignments"])
        r = client.patch(
            f"/api/v1/assignments/{assignment_id}",
            headers=rescue_h,
            json={"assignment_status": "on_site", "field_notes": "Reached Pandu lane by boat"},
        )
        assert_ok(r, 200, "rescue on_site")
        r = client.patch(
            f"/api/v1/assignments/{assignment_id}",
            headers=rescue_h,
            json={"assignment_status": "completed", "resolution_notes": "All 4 residents safely evacuated to SHL-01"},
        )
        assert_ok(r, 200, "rescue completed")
        print("OK Rescue team workflow: on_site -> completed (incident resolved)")

        # 8. Shelter manager login & RBAC
        r = client.post("/api/v1/auth/login", json={"email": "shelter@crisisgrid.demo", "password": "DemoShelter#2026"})
        assert_ok(r, 200, "shelter login")
        shl_h = {"Authorization": f"Bearer {r.json()['access_token']}"}
        # Cannot modify unassigned shelter SHL-02
        r = client.patch(
            "/api/v1/shelters/22222222-2222-4222-8222-222222222202",
            headers=shl_h,
            json={"current_occupancy": 250},
        )
        assert_ok(r, 403, "shelter manager restricted to assigned shelter")
        print("OK RBAC: shelter manager blocked from unassigned shelter SHL-02 (403)")

        # Record incoming water stock to SHL-01
        shelters = client.get("/api/v1/shelters", headers=shl_h).json()["shelters"]
        shl1 = next(s for s in shelters if s["code"] == "SHL-01")
        water_item = next(res for res in shl1["resources"] if res["resource_type"] == "water")
        r = client.post(
            f"/api/v1/shelters/{shl1['id']}/resources/{water_item['id']}/transactions",
            headers=shl_h,
            json={"transaction_type": "incoming", "quantity": 300, "notes": "Relief tanker arrival"},
        )
        assert_ok(r, 201, "incoming stock tx")
        assert r.json()["is_low_stock"] is False
        print(f"OK Shelter transaction: SHL-01 water {water_item['quantity']} -> {r.json()['new_quantity']} (shortage cleared)")

        # 9. Analytics + Satellite + CSV export
        assert_ok(client.get("/api/v1/analytics/overview", headers=admin_h), 200, "analytics overview")
        assert_ok(client.get("/api/v1/analytics/report", headers=admin_h), 200, "analytics report")
        csv_resp = client.get("/api/v1/analytics/export/csv", headers=admin_h)
        assert_ok(csv_resp, 200, "csv export")
        assert code in csv_resp.text
        sat_resp = client.get("/api/v1/satellite/layers", headers=admin_h)
        assert_ok(sat_resp, 200, "satellite layers")
        assert_ok(client.get("/api/v1/audit-logs", headers=admin_h), 200, "audit logs")
        print("OK Analytics, CSV Export, Satellite Layers, Audit Logs verified")

        # 10. Reset cleanly to baseline demo dataset
        assert_ok(client.post("/api/v1/demo/reset", headers=admin_h), 200, "demo reset")
        print("ALL E2E TESTS PASSED & DEMO STATE RESET CLEANLY!")


if __name__ == "__main__":
    main()
