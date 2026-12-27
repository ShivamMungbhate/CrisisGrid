"""End-to-end API & RBAC integration verification script for CrisisGrid."""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

from app.main import app
from app.services.ai.pipeline import analyse_incident
from app.services.ai.priority_scorer import score_priority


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
        assert re.fullmatch(r"CG-\d{4}-[A-HJ-NP-Z2-9]{12}", code), f"Unexpected tracking code format: {code}"
        print(f"OK Public submit -> {code} | AI={sub['ai_triage_preview']['predicted_category']} / {sub['ai_triage_preview']['recommended_priority']} ({sub['ai_triage_preview']['priority_score']})")

        # 4. Public tracking returns ONLY code, status, priority, and public timeline (no free-text notes)
        r = client.get(f"/api/v1/incidents/track/{code}")
        assert_ok(r, 200, "public track")
        tracked = r.json()["incident"]
        assert set(tracked.keys()) == {"tracking_code", "status", "final_priority", "status_history"}, tracked.keys()
        assert tracked["status_history"], "Expected public timeline entries"
        for entry in tracked["status_history"]:
            assert set(entry.keys()) == {"to_status", "created_at"}, entry.keys()
        print("OK Public track returns ONLY code, status, priority & public timeline (no free-text notes)")

        # 4b. AI priority whole-word matching + non-English & low-confidence urgent human review flags
        false_pos = score_priority(
            title="Elaborate check for minor damage",
            description="Blasted radio music near a harmless islander stall; no real emergency.",
            reported_category="other",
            predicted_category="other",
            category_confidence=0.80,
            people_affected=1,
            anyone_trapped=False,
            medical_required=False,
            food_water_required=False,
            has_coordinates=True,
            has_image=False,
        )
        lt_factor = next(f for f in false_pos["priority_factors"] if f["factor"] == "Life-threatening indicators")
        infra_factor = next(f for f in false_pos["priority_factors"] if f["factor"] == "Infrastructure, access & supplies")
        assert lt_factor["points"] == 0, f"Substring false positive matched: {lt_factor}"
        assert infra_factor["points"] == 0, f"Substring false positive matched: {infra_factor}"
        assert false_pos["needs_urgent_human_review"] is False
        non_en = analyse_incident(
            title="জরুরী সাহায্য প্রয়োজন",
            description="পানি ঘরের ভিতরে ঢুকে পড়েছে, পরিবারের লোক আটকে আছে",
            reported_category="other",
            location_address="Guwahati",
            lat=26.15,
            lng=91.74,
            people_affected=4,
            anyone_trapped=False,
            medical_required=False,
            food_water_required=False,
            submitted_at="2026-12-27T12:00:00+00:00",
            has_image=False,
            image_dhash=None,
            existing_candidates=[],
        )
        assert non_en["is_non_english"] is True and non_en["needs_urgent_human_review"] is True, non_en
        assert "URGENT HUMAN REVIEW REQUIRED" in non_en["ai_summary"]
        low_conf = score_priority(
            title="Unclear situation",
            description="Need help near main road",
            reported_category="other",
            predicted_category="other",
            category_confidence=0.28,
            people_affected=1,
            anyone_trapped=False,
            medical_required=False,
            food_water_required=False,
            has_coordinates=False,
            has_image=False,
        )
        assert low_conf["needs_urgent_human_review"] is True
        assert any("low_model_confidence" in x for x in low_conf["review_reasons"])

        # House fire -> minimum priority high
        house_fire = score_priority(
            title="House fire",
            description="Smoke seen coming from residential house.",
            reported_category="fire",
            predicted_category="other",
            category_confidence=0.60,
            people_affected=1,
            anyone_trapped=False,
            medical_required=False,
            food_water_required=False,
            has_coordinates=False,
            has_image=False,
        )
        assert house_fire["recommended_priority"] in ("high", "critical"), house_fire

        # Collapsed building -> "collapsed" counts like "collapse"
        collapsed = score_priority(
            title="Collapsed building",
            description="A two-storey building collapsed near the bazaar.",
            reported_category="infrastructure_damage",
            predicted_category="infrastructure_damage",
            category_confidence=0.80,
            people_affected=5,
            anyone_trapped=False,
            medical_required=False,
            food_water_required=False,
            has_coordinates=True,
            has_image=False,
        )
        lt_collapsed = next(f for f in collapsed["priority_factors"] if f["factor"] == "Life-threatening indicators")
        assert "collapsed" in lt_collapsed["detail"] and lt_collapsed["points"] >= 15, lt_collapsed

        # Assamese report -> non-English flag + urgent review + minimum priority high
        assamese = analyse_incident(
            title="আমাৰ ঘৰত বানপানী হৈছে",
            description="পানী বাঢ়ি আছে, জৰুৰী সহায় লাগে।",
            reported_category="other",
            location_address="Kamrup",
            lat=26.15,
            lng=91.74,
            people_affected=1,
            anyone_trapped=False,
            medical_required=False,
            food_water_required=False,
            submitted_at="2026-12-27T12:00:00+00:00",
            has_image=False,
            image_dhash=None,
            existing_candidates=[],
        )
        assert assamese["is_non_english"] is True and assamese["needs_urgent_human_review"] is True, assamese
        assert assamese["recommended_priority"] in ("high", "critical"), assamese
        print(
            f"OK Priority checks: house_fire={house_fire['recommended_priority']} ({house_fire['priority_score']}), "
            f"collapsed_lt={lt_collapsed['points']}pts, "
            f"assamese={assamese['recommended_priority']} (non_english={assamese['is_non_english']}, review={assamese['needs_urgent_human_review']})"
        )
        print("OK AI whole-word matching + non-English & low-confidence urgent review flags verified")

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
        rep_resp = client.get("/api/v1/analytics/report", headers=admin_h)
        assert_ok(rep_resp, 200, "analytics report")
        rep_json = rep_resp.json()
        assert rep_json["summary"]["dispatch_sample_count"] >= 1, rep_json["summary"]
        assert rep_json["summary"]["resolve_sample_count"] >= 1, rep_json["summary"]
        assert rep_json["summary"]["avg_time_to_dispatch_minutes"] is not None
        assert rep_json["summary"]["avg_time_to_resolve_minutes"] is not None
        assert "time_to_dispatch" in rep_json["response_times"] and "time_to_resolve" in rep_json["response_times"]
        print(
            f"OK Analytics response times: dispatch_avg={rep_json['summary']['avg_time_to_dispatch_minutes']}m "
            f"(n={rep_json['summary']['dispatch_sample_count']}), "
            f"resolve_avg={rep_json['summary']['avg_time_to_resolve_minutes']}m "
            f"(n={rep_json['summary']['resolve_sample_count']})"
        )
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
