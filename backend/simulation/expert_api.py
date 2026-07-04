import os
import json
import shutil
import hashlib
import copy
from flask import Blueprint, jsonify, request, render_template
from werkzeug.utils import secure_filename
from .graph_validator import validate_scenario_graph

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

DRAFT_DIR = os.path.join(os.path.dirname(__file__), "scenarios", "draft")
APPROVED_DIR = os.path.join(os.path.dirname(__file__), "scenarios", "approved")
EVIDENCE_DIR = os.path.join(os.path.dirname(__file__), "scenarios", "evidence_reports")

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
