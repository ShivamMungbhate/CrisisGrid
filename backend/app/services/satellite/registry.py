"""Registry exposing honest integration status of all satellite providers."""
from __future__ import annotations

from typing import Any, Dict, List

from app.services.satellite import bhuvan, copernicus, firms


def list_provider_statuses() -> List[Dict[str, Any]]:
    return [
        firms.get_status(),
        copernicus.get_status(),
        bhuvan.get_status(),
    ]
