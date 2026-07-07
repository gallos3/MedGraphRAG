import json
from typing import Dict, Any, Tuple, List

VALID_SOURCE_TYPES = {"ESC", "ACC_AHA", "PubMed", "Cochrane", "ExpertPanel"}
VALID_VALIDATION_STATUSES = {"draft", "under_review", "approved", "published", "rejected", "inactive"}
VALID_APPROVAL_STATUSES = {"draft", "under_review", "approved", "published", "rejected", "inactive"}
REQUIRED_SCORING_KEYS = {"diagnostic_accuracy", "patient_safety", "guideline_adherence", "resource_utilization", "time_to_intervention", "communication"}

def validate_scenario_graph(graph: Dict[str, Any]) -> Dict[str, Any]:
    result = {
        "valid": True,
        "errors": [],
        "warnings": []
    }
    
    def add_error(msg: str):
        result["errors"].append(msg)
        result["valid"] = False

    # 1. Top Level Keys
    required_keys = ["scenario_id", "versions", "title", "governance", "educational_framework", "ground_truth", "start_node", "nodes"]
    for k in required_keys:
        if k not in graph:
            add_error(f"Missing required top-level key: {k}")
            
    if not result["valid"]:
        return result

    # 2. Versions
    for vk in ["scenario_version", "guideline_version", "review_version"]:
        if vk not in graph["versions"]:
            add_error(f"Missing version key: {vk}")

    # 3. Governance
    gov = graph["governance"]
    if gov.get("validation_status") not in VALID_VALIDATION_STATUSES:
        add_error(f"Invalid validation_status: {gov.get('validation_status')}")
        
    for rk in ["clinical_review", "evidence_review"]:
        if rk not in gov:
            add_error(f"Missing governance key: {rk}")
            
    if "approval_history" not in gov or not isinstance(gov["approval_history"], list):
        add_error("approval_history must be a list")

    # 4. Educational Framework
    ed = graph["educational_framework"]
    if "learning_objectives" not in ed or not isinstance(ed["learning_objectives"], list):
        add_error("learning_objectives must be a list")
    if "competency_mapping" not in ed or not isinstance(ed["competency_mapping"], dict):
        add_error("competency_mapping must be a dict")

    # 5. Nodes
    start_node = graph["start_node"]
    nodes = graph["nodes"]
    if start_node not in nodes:
        add_error(f"start_node '{start_node}' not found in nodes")
        
    for node_id, node in nodes.items():
        if "clinical_state" not in node:
            add_error(f"Node '{node_id}' missing clinical_state")
        if "question" not in node:
            add_error(f"Node '{node_id}' missing question")
        
        if "evidence_assets" in node:
            if not isinstance(node["evidence_assets"], list):
                add_error(f"Node '{node_id}' evidence_assets must be a list")
            else:
                for idx, asset in enumerate(node["evidence_assets"]):
                    if "id" not in asset or "type" not in asset or "source" not in asset:
                        add_error(f"Node '{node_id}' evidence_assets[{idx}] missing id, type, or source")

        if "options" not in node:
            add_error(f"Node '{node_id}' missing options")
            continue
            
        for opt_id, opt in node["options"].items():
            if "text" not in opt or "next_node" not in opt:
                add_error(f"Node '{node_id}' Option '{opt_id}' missing text or next_node")
            
            nn = opt.get("next_node")
            if nn != "END" and nn not in nodes:
                add_error(f"Node '{node_id}' Option '{opt_id}' next_node '{nn}' does not exist")
                
            scoring = opt.get("scoring", {})
            for sk in REQUIRED_SCORING_KEYS:
                if sk not in scoring:
                    add_error(f"Node '{node_id}' Option '{opt_id}' missing scoring key: {sk}")
                elif not isinstance(scoring[sk], (int, float)):
                    add_error(f"Node '{node_id}' Option '{opt_id}' scoring key '{sk}' must be numeric")

            ev_paths = opt.get("evidence_pathways", {})
            for path_id, path in ev_paths.items():
                if "source_type" not in path:
                    add_error(f"Node '{node_id}' Option '{opt_id}' Pathway '{path_id}' missing source_type")
                elif path["source_type"] not in VALID_SOURCE_TYPES:
                    add_error(f"Node '{node_id}' Option '{opt_id}' Pathway '{path_id}' invalid source_type: {path['source_type']}")
                    
                if "approval_status" not in path:
                    add_error(f"Node '{node_id}' Option '{opt_id}' Pathway '{path_id}' missing approval_status")
                elif path["approval_status"] not in VALID_APPROVAL_STATUSES:
                    add_error(f"Node '{node_id}' Option '{opt_id}' Pathway '{path_id}' invalid approval_status: {path['approval_status']}")

    return result

def validate_graph_file(filepath: str) -> Dict[str, Any]:
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            graph = json.load(f)
        return validate_scenario_graph(graph)
    except Exception as e:
        return {"valid": False, "errors": [f"File parsing error: {e}"], "warnings": []}

if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        res = validate_graph_file(sys.argv[1])
        print(json.dumps(res, indent=2))
