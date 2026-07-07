"""
media_catalog.py
----------------
Deterministic registry for scenario-linked clinical media assets.
Separates authored scenario media from wild RAG uploads.
"""

import os
import json
from typing import Optional, Dict

_BASE_DIR = os.path.dirname(__file__)
MEDIA_ASSETS_DIR = os.path.join(_BASE_DIR, "scenarios", "media_assets")

def _ensure_dir():
    os.makedirs(MEDIA_ASSETS_DIR, exist_ok=True)

def resolve_asset(asset_id: str) -> Optional[Dict[str, str]]:
    """
    Looks up a deterministic asset by ID.
    Returns dict with url and type, or None if not found.
    For now, simply checks if a file starting with asset_id exists in media_assets/.
    """
    _ensure_dir()
    
    # We could have a manifest, but for Phase 1.5, file existence is enough.
    # The URL will map to a new route in expert_api or server.py that serves from MEDIA_ASSETS_DIR.
    # Let's assume extensions could be jpg, png.
    for ext in ['.jpg', '.png', '.jpeg']:
        filename = f"{asset_id}{ext}"
        if os.path.exists(os.path.join(MEDIA_ASSETS_DIR, filename)):
            return {
                "asset_id": asset_id,
                "url": f"http://localhost:5050/api/expert/media_assets/{filename}",
                "type": "image"
            }
    
    return None
