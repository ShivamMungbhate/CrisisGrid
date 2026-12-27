"""Orchestrates the full AI triage pipeline for a single emergency incident."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from app.services.ai.classifier import classifier
from app.services.ai.duplicate_detector import detect_potential_duplicates
from app.services.ai.priority_scorer import score_priority
from app.services.ai.summarizer import generate_summary


def analyse_incident(
    title: str,
    description: str,
    reported_category: str,
    location_address: str,
    lat: Optional[float],
    lng: Optional[float],
    people_affected: int,
    anyone_trapped: bool,
    medical_required: bool,
    food_water_required: bool,
    submitted_at: str,
    has_image: bool,
    image_dhash: Optional[str],
    existing_candidates: List[Dict[str, Any]],
) -> Dict[str, Any]:
    text = f"{title}. {description}"
    cls_result = classifier.predict(
        text=text,
        reported_category=reported_category,
        anyone_trapped=anyone_trapped,
        medical_required=medical_required,
    )

    prio_result = score_priority(
        title=title,
        description=description,
        reported_category=reported_category,
        predicted_category=cls_result["predicted_category"],
        category_confidence=cls_result["category_confidence"],
        people_affected=people_affected,
        anyone_trapped=anyone_trapped,
        medical_required=medical_required,
        food_water_required=food_water_required,
        has_coordinates=(lat is not None and lng is not None),
        has_image=has_image,
    )

    dup_result = detect_potential_duplicates(
        target_text=f"{title} {description} {location_address}",
        target_lat=lat,
        target_lng=lng,
        target_submitted_at=submitted_at,
        target_image_dhash=image_dhash,
        candidates=existing_candidates,
    )

    summary = generate_summary(
        reported_category=reported_category,
        predicted_category=cls_result["predicted_category"],
        priority_level=prio_result["recommended_priority"],
        priority_score=prio_result["priority_score"],
        people_affected=people_affected,
        location_address=location_address,
        anyone_trapped=anyone_trapped,
        medical_required=medical_required,
        food_water_required=food_water_required,
        has_coordinates=(lat is not None and lng is not None),
        potential_duplicates=dup_result["matches"],
        review_reasons=prio_result["review_reasons"],
    )

    return {
        "predicted_category": cls_result["predicted_category"],
        "category_confidence": cls_result["category_confidence"],
        "top_categories": cls_result["top_categories"],
        "recommended_priority": prio_result["recommended_priority"],
        "priority_score": prio_result["priority_score"],
        "priority_factors": prio_result["priority_factors"],
        "is_non_english": prio_result["is_non_english"],
        "needs_urgent_human_review": prio_result["needs_urgent_human_review"],
        "review_reasons": prio_result["review_reasons"],
        "ai_summary": summary,
        "potential_duplicates": dup_result["matches"],
        "model_name": cls_result["model_name"],
        "similarity_engine": dup_result["similarity_engine"],
        "disclaimer": "AI recommendation only. Human administrator verification required.",
    }
