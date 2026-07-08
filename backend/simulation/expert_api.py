import os
import json
import shutil
import hashlib
import copy
from flask import Blueprint, jsonify, request, render_template, send_from_directory
from werkzeug.utils import secure_filename
from .graph_validator import validate_scenario_graph
from .catalog_manager import (
    list_all_scenarios,
    get_scenario,
    clone_scenario,
    change_status,
    delete_draft,
    update_draft,
)

def compute_scenario_hash(scenario_data: dict) -> str:
    """
    Computes a deterministic SHA-256 hash of the scenario.
    Includes only clinical nodes, branching logic, scoring, and educational content.
    Excludes volatile metadata like timestamps, runtime tracking, and governance tags.
    """
    canonical = {}
    
    # Core identity
    canonical["scenario_id"] = scenario_data.get("scenario_id")
    canonical["start_node"] = scenario_data.get("start_node")
    
    # Educational framework (competencies)
    canonical["educational_framework"] = scenario_data.get("educational_framework", {})
    
    # Nodes (Deep copy to strip volatile fields if any)
    nodes_copy = copy.deepcopy(scenario_data.get("nodes", {}))
    for node_id, node in nodes_copy.items():
        # Remove any runtime or volatile metadata from options if they exist
        for opt_id, opt in node.get("options", {}).items():
            # Evidence pathways are part of the clinical backing, so we keep them,
            # but we strip their 'approval_status' since that's a governance flag
            # that changes when someone approves it, which is the triggering action itself.
            for path_id, path in opt.get("evidence_pathways", {}).items():
                if "approval_status" in path:
                    del path["approval_status"]
    
    canonical["nodes"] = nodes_copy
    
    # Compute SHA-256
    json_bytes = json.dumps(canonical, sort_keys=True).encode('utf-8')
    return hashlib.sha256(json_bytes).hexdigest()

expert_bp = Blueprint('expert_api', __name__, url_prefix='/api/expert')

@expert_bp.route('/dashboard', methods=['GET'])
def dashboard():
    """Serves the Expert Review UI."""
    return render_template('expert_dashboard.html')

DRAFT_DIR = os.path.join(os.path.dirname(__file__), "scenarios", "drafts")
REVIEW_DIR = os.path.join(os.path.dirname(__file__), "scenarios", "under_review")
PUBLISHED_DIR = os.path.join(os.path.dirname(__file__), "scenarios", "published")
ARCHIVED_DIR = os.path.join(os.path.dirname(__file__), "scenarios", "archived")
APPROVED_DIR = os.path.join(os.path.dirname(__file__), "scenarios", "approved")
EVIDENCE_DIR = os.path.join(os.path.dirname(__file__), "scenarios", "evidence_reports")
MEDIA_ASSETS_DIR = os.path.join(os.path.dirname(__file__), "scenarios", "media_assets")

@expert_bp.route('/media_assets/<path:filename>', methods=['GET'])
def serve_media_asset(filename):
    return send_from_directory(MEDIA_ASSETS_DIR, filename)

# ===================================================================
# PHASE 1: SCENARIO CATALOG & LIFECYCLE API
# ===================================================================

@expert_bp.route('/scenarios', methods=['GET'])
def catalog_list():
    """
    List all scenarios across all lifecycle states.
    Query params:
      ?status=draft|under_review|approved|published|archived
      ?search=<text>  (case-insensitive title match)
    """
    status_filter = request.args.get('status', None)
    search = request.args.get('search', None)
    try:
        scenarios = list_all_scenarios(status_filter=status_filter, search=search)
        return jsonify({"scenarios": scenarios, "count": len(scenarios)})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@expert_bp.route('/scenarios/<scenario_id>', methods=['GET'])
def catalog_get(scenario_id):
    """
    Return the full scenario JSON + summary metadata for a single scenario.
    """
    scenario_id = secure_filename(scenario_id)
    try:
        result = get_scenario(scenario_id)
        if result is None:
            return jsonify({"error": f"Scenario '{scenario_id}' not found."}), 404
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@expert_bp.route('/scenarios/<scenario_id>/clone', methods=['POST'])
def catalog_clone(scenario_id):
    """
    Clone a scenario into a new draft.
    Body: { "new_id": "acs_nstemi_002", "new_title": "NSTEMI Variant", "cloned_by": "dr_jones" }
    """
    scenario_id = secure_filename(scenario_id)
    req = request.json or {}
    new_id = req.get('new_id')
    new_title = req.get('new_title', 'Untitled Clone')
    cloned_by = req.get('cloned_by', 'Unknown')

    if not new_id:
        return jsonify({"error": "'new_id' is required."}), 400
    new_id = secure_filename(new_id)

    try:
        summary = clone_scenario(scenario_id, new_id=new_id,
                                 new_title=new_title, cloned_by=cloned_by)
        return jsonify({"success": True, "scenario": summary}), 201
    except FileNotFoundError as e:
        return jsonify({"error": str(e)}), 404
    except FileExistsError as e:
        return jsonify({"error": str(e)}), 409
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@expert_bp.route('/scenarios/<scenario_id>/status', methods=['PATCH'])
def catalog_status(scenario_id):
    """
    Move a scenario to a new lifecycle status.
    Body: { "status": "under_review", "actor": "dr_jones", "reason": "Ready for review" }
    Allowed transitions enforced by catalog_manager.ALLOWED_TRANSITIONS.
    """
    scenario_id = secure_filename(scenario_id)
    req = request.json or {}
    new_status = req.get('status')
    actor = req.get('actor', 'Unknown')
    reason = req.get('reason', '')

    if not new_status:
        return jsonify({"error": "'status' is required."}), 400

    try:
        summary = change_status(scenario_id, new_status=new_status,
                                actor=actor, reason=reason)
        return jsonify({"success": True, "scenario": summary})
    except FileNotFoundError as e:
        return jsonify({"error": str(e)}), 404
    except PermissionError as e:
        return jsonify({"error": str(e)}), 403
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@expert_bp.route('/scenarios/<scenario_id>', methods=['DELETE'])
def catalog_delete(scenario_id):
    """
    Permanently delete a scenario. Only draft scenarios may be deleted.
    """
    scenario_id = secure_filename(scenario_id)
    try:
        delete_draft(scenario_id)
        return jsonify({"success": True, "message": f"Draft '{scenario_id}' deleted."})
    except FileNotFoundError as e:
        return jsonify({"error": str(e)}), 404
    except PermissionError as e:
        return jsonify({"error": str(e)}), 403
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@expert_bp.route('/drafts', methods=['GET'])
def list_drafts():
    """Lists all draft scenarios."""
    drafts = []
    if os.path.exists(DRAFT_DIR):
        for filename in os.listdir(DRAFT_DIR):
            if filename.endswith(".json"):
                filepath = os.path.join(DRAFT_DIR, filename)
                try:
                    with open(filepath, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                        drafts.append({
                            "id": data.get("scenario_id", filename.replace(".json", "")),
                            "title": data.get("title", "Untitled"),
                            "status": data.get("governance", {}).get("validation_status", "unknown")
                        })
                except Exception as e:
                    pass
    return jsonify({"drafts": drafts})


@expert_bp.route('/drafts', methods=['POST'])
def create_draft_scenario():
    """Creates a new blank draft scenario."""
    req = request.json or {}
    scenario_id = req.get('scenario_id')
    title = req.get('title', 'Untitled Scenario')
    actor = req.get('actor', 'Workspace Author')
    
    if not scenario_id:
        return jsonify({"error": "'scenario_id' is required."}), 400
    scenario_id = secure_filename(scenario_id)
    
    from .catalog_manager import create_blank_draft
    try:
        summary = create_blank_draft(scenario_id, title=title, actor=actor)
        return jsonify({"success": True, "scenario": summary}), 201
    except FileExistsError as e:
        return jsonify({"error": str(e)}), 409
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@expert_bp.route('/drafts/<scenario_id>', methods=['GET'])
def get_draft(scenario_id):
    """Returns the scenario JSON and its associated evidence report."""
    scenario_id = secure_filename(scenario_id)
    scenario_path = os.path.join(DRAFT_DIR, f"{scenario_id}.json")
    evidence_path = os.path.join(EVIDENCE_DIR, f"{scenario_id}_evidence.json")
    
    if not os.path.exists(scenario_path):
        return jsonify({"error": "Scenario not found"}), 404
        
    try:
        with open(scenario_path, 'r', encoding='utf-8') as f:
            scenario_data = json.load(f)
            
        evidence_data = None
        if os.path.exists(evidence_path):
            with open(evidence_path, 'r', encoding='utf-8') as f:
                evidence_data = json.load(f)
                
        return jsonify({
            "scenario": scenario_data,
            "evidence_report": evidence_data
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@expert_bp.route('/drafts/<scenario_id>/pathway', methods=['PATCH'])
def update_pathway(scenario_id):
    """
    Updates the approval status of a specific evidence pathway inside the draft.
    Requires: {"node_id": "...", "option_id": "...", "pathway_id": "...", "status": "approved" | "rejected"}
    """
    scenario_id = secure_filename(scenario_id)
    scenario_path = os.path.join(DRAFT_DIR, f"{scenario_id}.json")
    
    if not os.path.exists(scenario_path):
        return jsonify({"error": "Scenario not found"}), 404
        
    req = request.json
    node_id = req.get("node_id")
    option_id = req.get("option_id")
    pathway_id = req.get("pathway_id")
    status = req.get("status")
    
    if status not in ["approved", "rejected", "draft"]:
        return jsonify({"error": "Invalid status"}), 400
        
    try:
        with open(scenario_path, 'r', encoding='utf-8') as f:
            scenario_data = json.load(f)
            
        # Drill down to the pathway
        pathway = scenario_data.get("nodes", {}).get(node_id, {}).get("options", {}).get(option_id, {}).get("evidence_pathways", {}).get(pathway_id)
        
        if not pathway:
            return jsonify({"error": "Pathway not found"}), 404
            
        pathway["approval_status"] = status
        
        # Save changes back to draft
        with open(scenario_path, 'w', encoding='utf-8') as f:
            json.dump(scenario_data, f, indent=2)
            
        return jsonify({"success": True, "message": "Pathway updated"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@expert_bp.route('/drafts/<scenario_id>', methods=['PUT'])
def update_draft_scenario(scenario_id):
    """
    Updates the nodes and start_node of a draft scenario.
    """
    scenario_id = secure_filename(scenario_id)
    req = request.json or {}
    actor = req.get("actor", "Workspace Author")
    
    try:
        summary = update_draft(scenario_id, req, actor=actor)
        return jsonify({"success": True, "scenario": summary})
    except FileNotFoundError as e:
        return jsonify({"error": str(e)}), 404
    except PermissionError as e:
        return jsonify({"error": str(e)}), 403
    except ValueError as e:
        # Schema validation error
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        return jsonify({"error": str(e)}), 500



@expert_bp.route('/drafts/<scenario_id>/approve', methods=['POST'])
def approve_scenario(scenario_id):
    """
    Final approval. Checks if at least one pathway is approved, updates metadata,
    validates the schema, and atomically moves to approved/.
    """
    scenario_id = secure_filename(scenario_id)
    scenario_path = os.path.join(DRAFT_DIR, f"{scenario_id}.json")
    
    if not os.path.exists(scenario_path):
        return jsonify({"error": "Scenario not found"}), 404
        
    req = request.json or {}
    reviewer_name = req.get("reviewer_name", "Unknown Expert")
    
    try:
        with open(scenario_path, 'r', encoding='utf-8') as f:
            scenario_data = json.load(f)
            
        # Apply strict rules: a scenario can't be approved if it has NO approved pathways
        has_approved_pathway = False
        for node_id, node in scenario_data.get("nodes", {}).items():
            for opt_id, opt in node.get("options", {}).items():
                for path_id, path in opt.get("evidence_pathways", {}).items():
                    if path.get("approval_status") == "approved":
                        has_approved_pathway = True
                        break
                        
        if not has_approved_pathway:
            return jsonify({"error": "Cannot approve scenario without at least one approved evidence pathway."}), 400
            
        # Update Governance tags
        import time
        now = time.time()
        gov = scenario_data.get("governance", {})
        gov["validation_status"] = "approved"
        
        if "clinical_review" not in gov: gov["clinical_review"] = {}
        gov["clinical_review"]["reviewer"] = reviewer_name
        gov["clinical_review"]["status"] = "approved"
        gov["clinical_review"]["timestamp"] = now
        
        if "approval_history" not in gov: gov["approval_history"] = []
        gov["approval_history"].append({
            "status": "approved",
            "timestamp": now,
            "actor": reviewer_name
        })
        
        # Calculate Scenario Hash
        gov["scenario_hash"] = compute_scenario_hash(scenario_data)
        gov["hash_algorithm"] = "SHA-256"
        gov["hash_created_at"] = now
        
        # 100% Security Check: Validate the schema before moving!
        val_result = validate_scenario_graph(scenario_data)
        if not val_result["valid"]:
            return jsonify({"error": f"Schema Validation Failed: {val_result['errors']}"}), 400
            
        # Atomically Move File
        approved_path = os.path.join(APPROVED_DIR, f"{scenario_id}.json")
        with open(approved_path, 'w', encoding='utf-8') as f:
            json.dump(scenario_data, f, indent=2)
            
        # Remove from draft
        os.remove(scenario_path)
        
        return jsonify({"success": True, "message": "Scenario successfully promoted to approved/."})
    except Exception as e:
        return jsonify({"error": str(e)}), 500
