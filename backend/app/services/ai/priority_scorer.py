"""Explainable emergency priority scoring engine.

Every point awarded is decomposed into transparent factors so administrators can inspect
the reasoning and override the recommendation with a documented justification.
"""
from __future__ import annotations

from typing import Dict, List

LIFE_THREAT_KEYWORDS = {
    "drowning", "swept", "collapse", "buried", "unconscious", "bleeding", "blast",
    "cylinder", "electrocution", "live wire", "snakebite", "cardiac", "labor", "oxygen",
    "rapidly rising", "rooftop", "chest deep", "fire spreading", "toxic smoke",
}

ACCESSIBILITY_KEYWORDS = {
    "cut off", "blocked", "washed away", "impassable", "island", "no access",
    "bridge", "landslide", "submerged road", "isolated", "stranded",
}

INFRA_KEYWORDS = {
    "bridge", "embankment", "power pole", "substation", "tower", "pipeline",
    "school", "wall collapsed", "transformer", "dam", "culvert",
}


def score_priority(
    title: str,
    description: str,
    reported_category: str,
    predicted_category: str,
    category_confidence: float,
    people_affected: int,
    anyone_trapped: bool,
    medical_required: bool,
    food_water_required: bool,
    has_coordinates: bool,
    has_image: bool,
) -> Dict:
    text = f"{title} {description}".lower()
    factors: List[Dict] = []

    # 1. Life-threatening context (0–25 pts)
    matched_lt = [kw for kw in LIFE_THREAT_KEYWORDS if kw in text]
    lt_pts = 0
    if matched_lt:
        lt_pts = min(25, 11 + 4 * len(matched_lt))
    elif predicted_category in ("fire", "trapped_person", "medical_emergency"):
        lt_pts = 12
    factors.append({
        "factor": "Life-threatening indicators",
        "points": lt_pts,
        "max_points": 25,
        "detail": (
            f"Detected signals: {', '.join(matched_lt[:4])}"
            if matched_lt
            else ("High-risk category detected" if lt_pts else "No acute life-threat keywords detected")
        ),
    })

    # 2. People trapped (0–25 pts)
    trapped_pts = 25 if anyone_trapped or predicted_category == "trapped_person" else 0
    factors.append({
        "factor": "People trapped / stranded",
        "points": trapped_pts,
        "max_points": 25,
        "detail": "Reporter indicated trapped individuals or rescue need" if trapped_lt(anyone_trapped, predicted_category) else "No trapped status flagged",
    })

    # 3. Medical emergency (0–18 pts)
    med_pts = 18 if medical_required else (14 if predicted_category == "medical_emergency" else 0)
    factors.append({
        "factor": "Medical assistance required",
        "points": med_pts,
        "max_points": 18,
        "detail": "Medical support explicitly flagged" if medical_required else ("Classified as medical emergency" if med_pts else "No urgent medical flag"),
    })

    # 4. Affected population scale (0–16 pts)
    if people_affected >= 50:
        pop_pts = 16
    elif people_affected >= 20:
        pop_pts = 12
    elif people_affected >= 6:
        pop_pts = 8
    elif people_affected >= 2:
        pop_pts = 5
    else:
        pop_pts = 2
    factors.append({
        "factor": "People affected",
        "points": pop_pts,
        "max_points": 16,
        "detail": f"{people_affected} person(s) reported affected",
    })

    # 5. Infrastructure / access / supply impact (0–10 pts)
    matched_infra = [kw for kw in INFRA_KEYWORDS if kw in text]
    matched_acc = [kw for kw in ACCESSIBILITY_KEYWORDS if kw in text]
    infra_pts = 0
    detail_parts = []
    if matched_infra or predicted_category == "infrastructure_damage":
        infra_pts += 5
        detail_parts.append("critical infrastructure impact")
    if matched_acc or predicted_category == "road_blockage":
        infra_pts += 3
        detail_parts.append("restricted rescue accessibility")
    if food_water_required or predicted_category in ("food_shortage", "water_shortage"):
        infra_pts += 2
        detail_parts.append("essential food/water need")
    infra_pts = min(10, infra_pts)
    factors.append({
        "factor": "Infrastructure, access & supplies",
        "points": infra_pts,
        "max_points": 10,
        "detail": ", ".join(detail_parts).capitalize() if detail_parts else "No severe access/utility disruption flagged",
    })

    # 6. Report completeness / confidence (0–6 pts)
    conf_pts = 0
    conf_details = []
    if has_coordinates:
        conf_pts += 2
        conf_details.append("GPS/map pin")
    if has_image:
        conf_pts += 2
        conf_details.append("photo evidence")
    if category_confidence >= 0.45:
        conf_pts += 2
        conf_details.append(f"model confidence {int(category_confidence * 100)}%")
    factors.append({
        "factor": "Report verifiability & confidence",
        "points": conf_pts,
        "max_points": 6,
        "detail": "Includes: " + ", ".join(conf_details) if conf_details else "Limited metadata — verify carefully",
    })

    total_score = float(min(100, sum(f["points"] for f in factors)))

    if total_score >= 70 or (anyone_trapped and medical_required):
        level = "critical"
    elif total_score >= 46:
        level = "high"
    elif total_score >= 25:
        level = "medium"
    else:
        level = "low"

    return {
        "recommended_priority": level,
        "priority_score": round(total_score, 1),
        "priority_factors": factors,
    }


def trapped_lt(anyone_trapped: bool, predicted_category: str) -> bool:
    return bool(anyone_trapped or predicted_category == "trapped_person")
