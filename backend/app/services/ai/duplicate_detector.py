"""Duplicate incident detection combining text similarity, Haversine distance,
time proximity, and optional OpenCV perceptual image hashing (dHash).

Uses sentence-transformers ('all-MiniLM-L6-v2') ONLY when explicitly enabled via
ENABLE_TRANSFORMER_SIMILARITY=true and available locally; otherwise uses TF-IDF
cosine similarity cleanly and reports the exact engine executed.

Never auto-deletes reports — only flags potential duplicates for human review.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.core.config import settings

_st_model = None
_st_attempted = False


def _get_sentence_transformer():
    global _st_model, _st_attempted
    if _st_attempted:
        return _st_model
    _st_attempted = True
    if not settings.ENABLE_TRANSFORMER_SIMILARITY:
        return None
    try:
        from sentence_transformers import SentenceTransformer

        _st_model = SentenceTransformer("all-MiniLM-L6-v2")
    except Exception:
        _st_model = None
    return _st_model


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lam = math.radians(lng2 - lng1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lam / 2) ** 2
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def compute_image_dhash(image_path: Path, hash_size: int = 8) -> Optional[str]:
    """Compute a 64-bit difference hash (dHash) using OpenCV when an image is uploaded."""
    try:
        import cv2

        img = cv2.imread(str(image_path), cv2.IMREAD_GRAYSCALE)
        if img is None:
            return None
        resized = cv2.resize(img, (hash_size + 1, hash_size))
        diff = resized[:, 1:] > resized[:, :-1]
        bits = diff.flatten().astype(int)
        hex_str = f"{int(''.join(str(b) for b in bits), 2):016x}"
        return hex_str
    except Exception:
        return None


def dhash_similarity(h1: Optional[str], h2: Optional[str]) -> Optional[float]:
    if not h1 or not h2 or len(h1) != len(h2):
        return None
    try:
        b1 = int(h1, 16)
        b2 = int(h2, 16)
        hamming = bin(b1 ^ b2).count("1")
        total_bits = len(h1) * 4
        return round(max(0.0, 1.0 - hamming / total_bits), 3)
    except ValueError:
        return None


def _parse_iso(ts: Optional[str]) -> Optional[datetime]:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


def detect_potential_duplicates(
    target_text: str,
    target_lat: Optional[float],
    target_lng: Optional[float],
    target_submitted_at: Optional[str],
    target_image_dhash: Optional[str],
    candidates: List[Dict[str, Any]],
    threshold: float = 0.56,
    max_results: int = 3,
) -> Dict[str, Any]:
    """Compare a new/target incident against existing incidents."""
    if not candidates:
        return {"similarity_engine": "tfidf_cosine", "matches": []}

    st_model = _get_sentence_transformer()
    texts = [target_text] + [
        f"{c.get('title', '')} {c.get('description', '')} {c.get('location_address', '')}"
        for c in candidates
    ]

    if st_model is not None:
        engine = "sentence_transformer (all-MiniLM-L6-v2)"
        embs = st_model.encode(texts, normalize_embeddings=True)
        sims = np.dot(embs[1:], embs[0])
    else:
        engine = "tfidf_cosine (scikit-learn fallback)"
        vec = TfidfVectorizer(ngram_range=(1, 2), stop_words="english", sublinear_tf=True)
        mat = vec.fit_transform(texts)
        sims = cosine_similarity(mat[0:1], mat[1:]).flatten()

    target_dt = _parse_iso(target_submitted_at)
    matches: List[Dict[str, Any]] = []

    for idx, cand in enumerate(candidates):
        text_sim = float(max(0.0, sims[idx]))
        geo_score = 0.5
        dist_km: Optional[float] = None
        if (
            target_lat is not None
            and target_lng is not None
            and cand.get("lat") is not None
            and cand.get("lng") is not None
        ):
            dist_km = haversine_km(target_lat, target_lng, float(cand["lat"]), float(cand["lng"]))
            # Full proximity score <= 0.5km, decays smoothly to 0 at 10km
            geo_score = max(0.0, min(1.0, 1.0 - (dist_km / 10.0)))

        time_score = 0.5
        time_diff_hours: Optional[float] = None
        cand_dt = _parse_iso(cand.get("submitted_at"))
        if target_dt and cand_dt:
            time_diff_hours = abs((target_dt - cand_dt).total_seconds()) / 3600.0
            # Full score within 1 hour, decays to 0 at 72 hours
            time_score = max(0.0, min(1.0, 1.0 - (time_diff_hours / 72.0)))

        img_sim = dhash_similarity(target_image_dhash, cand.get("image_dhash"))

        # Weighted fusion
        if img_sim is not None:
            combined = 0.48 * text_sim + 0.28 * geo_score + 0.14 * time_score + 0.10 * img_sim
        else:
            combined = 0.54 * text_sim + 0.30 * geo_score + 0.16 * time_score

        if combined >= threshold or (dist_km is not None and dist_km <= 0.6 and text_sim >= 0.38):
            matches.append(
                {
                    "incident_id": cand["id"],
                    "tracking_code": cand["tracking_code"],
                    "title": cand["title"],
                    "status": cand["status"],
                    "location_address": cand["location_address"],
                    "combined_score": round(float(combined), 3),
                    "text_similarity": round(text_sim, 3),
                    "distance_km": round(dist_km, 2) if dist_km is not None else None,
                    "time_diff_hours": round(time_diff_hours, 1) if time_diff_hours is not None else None,
                    "image_similarity": img_sim,
                }
            )

    matches.sort(key=lambda m: m["combined_score"], reverse=True)
    return {"similarity_engine": engine, "matches": matches[:max_results]}
