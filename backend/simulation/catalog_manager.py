"""
catalog_manager.py
-----------------
Service layer for Scenario Catalog lifecycle management.
Provides file-system based CRUD over the normalized catalog directories:
  - published/
  - drafts/
  - under_review/
  - approved/
  - archived/
  - quarantine/

JSON is the strict source of truth.
RuntimeEngine reads ONLY from published/.
"""

import os
import json
import uuid
import shutil
import copy
import time
from typing import List, Dict, Any, Optional
from .graph_validator import validate_scenario_graph

# Lifecycle directories — relative to this file's location
_BASE_DIR = os.path.join(os.path.dirname(__file__), "scenarios")

LIFECYCLE_DIRS = {
    "draft":        os.path.join(_BASE_DIR, "drafts"),
    "under_review": os.path.join(_BASE_DIR, "under_review"),
    "approved":     os.path.join(_BASE_DIR, "approved"),
    "published":    os.path.join(_BASE_DIR, "published"),
    "archived":     os.path.join(_BASE_DIR, "archived"),
    "quarantine":   os.path.join(_BASE_DIR, "quarantine"),
}

# Allowed lifecycle status transitions
ALLOWED_TRANSITIONS = {
    "draft":        {"under_review", "archived"},
    "under_review": {"approved", "draft"},
    "approved":     {"published", "draft"},
    "published":    {"archived"},
    "archived":     {"draft"},
}

def _ensure_dirs():
    for d in LIFECYCLE_DIRS.values():
        os.makedirs(d, exist_ok=True)

def _now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

def _iso_to_display(iso: Optional[str]) -> str:
    if not iso:
        return "—"
    return iso.replace("T", " ").replace("Z", " UTC")

def _status_from_dir(dirpath: str) -> str:
    for status, path in LIFECYCLE_DIRS.items():
        if os.path.normpath(dirpath) == os.path.normpath(path):
            return status
    return "unknown"

def _find_scenario_file(scenario_id: str) -> Optional[tuple[str, str]]:
    """
    Locate a scenario by ID across all lifecycle directories.
    Returns (filepath, status) or (None, None) if not found.
    Prefers an exact filename match: {scenario_id}.json
    """
    for status, dirpath in LIFECYCLE_DIRS.items():
        fpath = os.path.join(dirpath, f"{scenario_id}.json")
        if os.path.exists(fpath):
            return fpath, status
    return None, None

def _load_json(filepath: str) -> Dict[str, Any]:
    with open(filepath, 'r', encoding='utf-8') as f:
        return json.load(f)

def _save_json(filepath: str, data: Dict[str, Any]):
    with open(filepath, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

def _build_summary(data: Dict, status: str, filename: str) -> Dict:
    """Build a catalog summary record from a JSON scenario."""
    gov = data.get("governance", {})
    versions = data.get("versions", {})
    audit = data.get("audit", {})
    nodes = data.get("nodes", {})
    branch_count = sum(len(n.get("options", {})) for n in nodes.values())

    return {
        "id":             data.get("scenario_id", filename.replace(".json", "")),
        "filename":       filename,
        "title":          data.get("title", "Untitled"),
        "status":         status,
        "version":        versions.get("scenario_version", "1.0.0"),
        "governance_hash": gov.get("scenario_hash", "N/A"),
        "reviewer":       gov.get("clinical_review", {}).get("reviewer", "—"),
        "last_modified":  audit.get("edited_at") or audit.get("created_at") or "—",
        "created_by":     audit.get("created_by", "—"),
        "created_at":     audit.get("created_at", "—"),
        "published_by":   audit.get("published_by", "—"),
        "published_at":   audit.get("published_at", "—"),
        "node_count":     len(nodes),
        "branch_count":   branch_count,
    }


# -----------------------------------------------------------------------
# PUBLIC API
# -----------------------------------------------------------------------

def list_all_scenarios(status_filter: Optional[str] = None,
                       search: Optional[str] = None) -> List[Dict]:
    """
    Return a list of all scenario summaries across all lifecycle directories.
    Optionally filter by status and/or search text (case-insensitive title match).
    """
    _ensure_dirs()
    results = []
    dirs_to_scan = {k: v for k, v in LIFECYCLE_DIRS.items()
                    if status_filter is None or k == status_filter}

    for status, dirpath in dirs_to_scan.items():
        for filename in sorted(os.listdir(dirpath)):
            if not filename.endswith(".json"):
                continue
            filepath = os.path.join(dirpath, filename)
            try:
                data = _load_json(filepath)
                summary = _build_summary(data, status, filename)
                if search and search.lower() not in summary["title"].lower():
                    continue
                results.append(summary)
            except Exception:
                pass

    return results


def get_scenario(scenario_id: str) -> Optional[Dict]:
    """Return the full scenario JSON + summary metadata, or None if not found."""
    filepath, status = _find_scenario_file(scenario_id)
    if not filepath:
        return None
    data = _load_json(filepath)
    return {
        "summary": _build_summary(data, status, os.path.basename(filepath)),
        "scenario": data,
    }


def clone_scenario(scenario_id: str,
                   new_id: str,
                   new_title: str,
                   cloned_by: str = "System") -> Dict:
    """
    Duplicate a scenario under a new ID. The clone always lands in drafts/
    with governance and analytics cleared and audit metadata reset.
    """
    _ensure_dirs()
    filepath, _ = _find_scenario_file(scenario_id)
    if not filepath:
        raise FileNotFoundError(f"Scenario '{scenario_id}' not found.")

    data = copy.deepcopy(_load_json(filepath))

    # Sanitize — remove governance identity from the clone
    data["scenario_id"] = new_id
    data["title"] = new_title
    data["versions"]["scenario_version"] = "1.0.0"
    gov = data.setdefault("governance", {})
    gov.pop("scenario_hash", None)
    gov.pop("hash_algorithm", None)
    gov.pop("hash_created_at", None)
    gov.pop("approval_history", None)
    gov["validation_status"] = "draft"
    if "clinical_review" in gov:
        gov["clinical_review"] = {}

    # Fresh audit trail
    data["audit"] = {
        "created_by":   cloned_by,
        "created_at":   _now_iso(),
        "edited_by":    cloned_by,
        "edited_at":    _now_iso(),
        "change_reason": f"Cloned from {scenario_id}",
    }

    dest = os.path.join(LIFECYCLE_DIRS["draft"], f"{new_id}.json")
    if os.path.exists(dest):
        raise FileExistsError(f"A scenario with ID '{new_id}' already exists in drafts.")

    _save_json(dest, data)
    return _build_summary(data, "draft", f"{new_id}.json")


def change_status(scenario_id: str,
                  new_status: str,
                  actor: str = "System",
                  reason: str = "") -> Dict:
    """
    Move a scenario between lifecycle directories.
    Enforces the allowed transition table.
    When moving to 'published', archives any existing published version first.
    """
    if new_status not in LIFECYCLE_DIRS:
        raise ValueError(f"Unknown status: '{new_status}'")

    filepath, current_status = _find_scenario_file(scenario_id)
    if not filepath:
        raise FileNotFoundError(f"Scenario '{scenario_id}' not found.")

    allowed = ALLOWED_TRANSITIONS.get(current_status, set())
    if new_status not in allowed:
        raise PermissionError(
            f"Transition '{current_status}' → '{new_status}' is not permitted."
        )

    data = _load_json(filepath)

    # If publishing, archive any existing published version of the same scenario_id
    if new_status == "published":
        existing_pub = os.path.join(LIFECYCLE_DIRS["published"], f"{scenario_id}.json")
        if os.path.exists(existing_pub):
            old_data = _load_json(existing_pub)
            old_ver = old_data.get("versions", {}).get("scenario_version", "x.x.x")
            archive_name = f"{scenario_id}_v{old_ver.replace('.', '_')}.json"
            shutil.move(existing_pub,
                        os.path.join(LIFECYCLE_DIRS["archived"], archive_name))
        audit = data.setdefault("audit", {})
        audit["published_by"] = actor
        audit["published_at"] = _now_iso()

    # Update governance status
    data.setdefault("governance", {})["validation_status"] = new_status

    # Update audit
    audit = data.setdefault("audit", {})
    audit["edited_by"] = actor
    audit["edited_at"] = _now_iso()
    if reason:
        audit["change_reason"] = reason

    # Move to new directory
    dest = os.path.join(LIFECYCLE_DIRS[new_status], f"{scenario_id}.json")
    _save_json(dest, data)
    os.remove(filepath)

    return _build_summary(data, new_status, f"{scenario_id}.json")


def create_blank_draft(scenario_id: str, title: str, actor: str = "System") -> Dict:
    """
    Creates a new blank scenario draft.
    """
    filepath, _ = _find_scenario_file(scenario_id)
    if filepath:
        raise FileExistsError(f"Scenario '{scenario_id}' already exists.")

    now = _now_iso()
    new_data = {
        "scenario_id": scenario_id,
        "title": title,
        "versions": {
            "scenario_version": "1.0.0",
            "guideline_version": "1.0",
            "review_version": "1.0"
        },
        "governance": {
            "validation_status": "draft",
            "clinical_review": {},
            "evidence_review": {},
            "approval_history": []
        },
        "educational_framework": {
            "learning_objectives": [],
            "competency_mapping": {}
        },
        "ground_truth": {},
        "audit": {
            "created_by": actor,
            "created_at": now,
            "edited_by": actor,
            "edited_at": now,
            "change_reason": "Initial creation"
        },
        "start_node": "start",
        "nodes": {
            "start": {
                "question": "Start Scenario",
                "type": "start",
                "clinical_state": {
                    "patient_status": "Initial Presentation",
                    "mediaUrl": ""
                },
                "evidence_assets": [],
                "options": {}
            }
        }
    }

    dest = os.path.join(LIFECYCLE_DIRS["draft"], f"{scenario_id}.json")
    _save_json(dest, new_data)
    return _build_summary(new_data, "draft", f"{scenario_id}.json")

def update_draft(scenario_id: str, new_data: Dict, actor: str = "System") -> Dict:
    """
    Update a draft scenario with new graph data.
    Implements a controlled merge: overwrites only nodes, start_node,
    while preserving identity, governance, and auditing (except edited_at).
    """
    filepath, status = _find_scenario_file(scenario_id)
    if not filepath:
        raise FileNotFoundError(f"Scenario '{scenario_id}' not found.")
    if status != "draft":
        raise PermissionError("Only draft scenarios may be updated.")

    data = _load_json(filepath)

    # Apply controlled merge
    if "nodes" in new_data:
        data["nodes"] = new_data["nodes"]
    if "start_node" in new_data:
        data["start_node"] = new_data["start_node"]

    # Validate before saving
    val_result = validate_scenario_graph(data)
    if not val_result["valid"]:
        raise ValueError(f"Schema Validation Failed: {val_result['errors']}")

    # Update audit
    audit = data.setdefault("audit", {})
    audit["edited_by"] = actor
    audit["edited_at"] = _now_iso()
    audit["change_reason"] = "Visual workspace authoring update"

    _save_json(filepath, data)
    return _build_summary(data, status, f"{scenario_id}.json")


def delete_draft(scenario_id: str) -> bool:
    """
    Permanently delete a scenario only if it is in draft status.
    Raises PermissionError for any other status.
    """
    filepath, status = _find_scenario_file(scenario_id)
    if not filepath:
        raise FileNotFoundError(f"Scenario '{scenario_id}' not found.")
    if status != "draft":
        raise PermissionError("Only draft scenarios may be deleted.")
    os.remove(filepath)
    return True
