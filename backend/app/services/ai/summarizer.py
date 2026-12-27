"""Deterministic, grounded incident intelligence summary generator.

Produces concise operational summaries strictly from actual incident records and
analysis outputs — never invents facts or unverified claims.
"""
from __future__ import annotations

from typing import Any, Dict, List


def generate_summary(
    reported_category: str,
    predicted_category: str,
    priority_level: str,
    priority_score: float,
    people_affected: int,
    location_address: str,
    anyone_trapped: bool,
    medical_required: bool,
    food_water_required: bool,
    has_coordinates: bool,
    potential_duplicates: List[Dict[str, Any]],
    review_reasons: List[str] | None = None,
) -> str:
    cat_label = predicted_category.replace("_", " ")
    rep_label = reported_category.replace("_", " ")

    sentences: List[str] = [
        f"Incoming {rep_label} report near {location_address} was classified by the baseline AI model as {cat_label} "
        f"with a suggested {priority_level.upper()} priority (score {priority_score:.0f}/100)."
    ]

    needs: List[str] = []
    if anyone_trapped:
        needs.append("trapped individuals requiring extraction")
    if medical_required:
        needs.append("urgent medical assistance")
    if food_water_required:
        needs.append("drinking water or food rations")

    if needs:
        sentences.append(
            f"Approximately {people_affected} person(s) reported affected with flags for {', '.join(needs)}."
        )
    else:
        sentences.append(f"Approximately {people_affected} person(s) reported affected; no trapped or medical flags set.")

    if not has_coordinates:
        sentences.append("Exact GPS coordinates are unavailable — manual verification of location is recommended.")

    if review_reasons:
        sentences.append(
            f"URGENT HUMAN REVIEW REQUIRED ({', '.join(review_reasons)}): baseline English model may be unreliable for this report."
        )

    if potential_duplicates:
        codes = ", ".join(d["tracking_code"] for d in potential_duplicates[:2])
        sentences.append(
            f"{len(potential_duplicates)} nearby/similar report(s) ({codes}) detected and flagged for administrator review; no records were deleted."
        )

    sentences.append("Recommendation only — human verification and dispatch approval required.")
    return " ".join(sentences)
