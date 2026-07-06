import json
import time
import uuid
import copy
from typing import Dict, Any, List
from .graph_validator import validate_scenario_graph
import sys
import os

import hmac
import hashlib

# Ensure backend is in path to import physiology_engine
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import physiology_engine

def generate_pseudonymous_id(learner_id: str, secret_key: str = None) -> str:
    """Hash the learner_id to ensure anonymity in analytics."""
    if secret_key is None:
        secret_key = os.environ.get("LEARNER_ID_SALT", "fallback_local_salt_do_not_use_in_prod")
    
    if not learner_id:
        return "anonymous"
    return hmac.new(secret_key.encode('utf-8'), learner_id.encode('utf-8'), hashlib.sha256).hexdigest()

class SessionState:
    def __init__(self, scenario_id: str, start_node: str, scenario_version: int = 1, scenario_hash: str = "legacy", pseudonymous_id: str = "anonymous"):
        self.session_id: str = str(uuid.uuid4())
        self.scenario_id: str = scenario_id
        self.scenario_version: int = scenario_version
        self.scenario_hash: str = scenario_hash
        self.pseudonymous_id: str = pseudonymous_id
        self.current_node: str = start_node
        self.cumulative_scores: Dict[str, float] = {
            "diagnostic_accuracy": 0,
            "patient_safety": 0,
            "guideline_adherence": 0,
            "resource_utilization": 0,
            "time_to_intervention": 0,
            "communication": 0
        }
        self.achieved_objectives: List[str] = []
        self.physiology_state: Dict[str, Any] = {}
        self.approved_evidence_used: List[Dict[str, Any]] = []
        self.audit_log: List[Dict[str, Any]] = []

    def to_dict(self) -> Dict[str, Any]:
        return {
            "session_id": self.session_id,
            "scenario_id": self.scenario_id,
            "scenario_version": self.scenario_version,
            "scenario_hash": self.scenario_hash,
            "pseudonymous_id": self.pseudonymous_id,
            "current_node": self.current_node,
            "cumulative_scores": self.cumulative_scores,
            "achieved_objectives": self.achieved_objectives,
            "physiology_state": self.physiology_state,
            "approved_evidence_used": self.approved_evidence_used,
            "audit_log": self.audit_log
        }


class SimulationRuntime:
    def __init__(self, scenario_json_path: str, learner_id: str = None):
        with open(scenario_json_path, 'r', encoding='utf-8') as f:
            raw_scenario = json.load(f)

        val_result = validate_scenario_graph(raw_scenario)
        if not val_result["valid"]:
            raise ValueError(f"Invalid scenario graph: {val_result['errors']}")

        self.scenario = self._sanitize_scenario(raw_scenario)
        version = self.scenario.get("versions", {}).get("current_version", 1)
        if type(version) is not int: version = 1
        
        scenario_hash = self.scenario.get("governance", {}).get("scenario_hash", "legacy")
        pseudonymous_id = generate_pseudonymous_id(learner_id)
        
        self.state = SessionState(self.scenario["scenario_id"], self.scenario["start_node"], version, scenario_hash, pseudonymous_id)
        
        # Phase 3: Physiology Engine Initialization
        # We start with a fresh state for this session
        physiology_engine.reset_vitals()
        import random
        case_seed = random.randint(1, 10000)
        physiology_engine.set_seed(case_seed)
        
        start_node_data = self.scenario["nodes"][self.state.current_node]
        if "clinical_state" in start_node_data and "physiology_triggers" in start_node_data["clinical_state"]:
            triggers = start_node_data["clinical_state"]["physiology_triggers"]
            if "disease_progression" in triggers:
                disease = triggers["disease_progression"].replace("_onset", "")
                physiology_engine.initialize_vitals(disease)
                self.state.physiology_state = copy.deepcopy(physiology_engine.get_current_vitals() or {})

    def _sanitize_scenario(self, raw: Dict[str, Any]) -> Dict[str, Any]:
        sanitized = dict(raw)
        if "ground_truth" in sanitized:
            del sanitized["ground_truth"]

        nodes = sanitized.get("nodes", {})
        for node_id, node in nodes.items():
            options = node.get("options", {})
            for opt_id, opt in options.items():
                ev_paths = opt.get("evidence_pathways", {})
                approved_paths = {}
                for path_id, path_data in ev_paths.items():
                    if path_data.get("approval_status") == "approved":
                        approved_paths[path_id] = path_data
                opt["evidence_pathways"] = approved_paths

        sanitized["nodes"] = nodes
        return sanitized

    def get_current_node_data(self) -> Dict[str, Any]:
        if self.state.current_node == "END":
            return {"status": "FINISHED", "text": "Simulation Complete."}
        return self.scenario["nodes"][self.state.current_node]

    def select_option(self, option_id: str, semantic_mapping: Dict[str, Any] = None) -> Dict[str, Any]:
        if self.state.current_node == "END":
            raise ValueError("Simulation already ended.")

        node = self.scenario["nodes"][self.state.current_node]
        if option_id not in node["options"]:
            raise ValueError(f"Invalid option '{option_id}' for node '{self.state.current_node}'")

        opt = node["options"][option_id]
        timestamp = time.time()
        
        # Phase 3: Physiology State Integration & Snapshots
        phys_state_before = copy.deepcopy(self.state.physiology_state)
        phys_effects = opt.get("physiology_effects", {})
        
        if "treatment" in phys_effects:
            physiology_engine.apply_drug(phys_effects["treatment"])
            
        phys_state_after = copy.deepcopy(physiology_engine.get_current_vitals() or {})
        
        obj_triggered = opt.get("objective_assessment", {})
        scores_applied = opt.get("scoring", {})
        
        ev_used = []
        for path_id, path_data in opt.get("evidence_pathways", {}).items():
            ev_summary = {
                "source_type": path_data.get("source_type"),
                "guideline": path_data.get("guideline"),
                "passage_id": path_data.get("passage_id")
            }
            ev_used.append(ev_summary)
            self.state.approved_evidence_used.append(ev_summary)

        # Update State
        for key, delta in scores_applied.items():
            if key in self.state.cumulative_scores:
                self.state.cumulative_scores[key] += delta

        for obj_key, obj_val in obj_triggered.items():
            if obj_val == "Achieved" and obj_key not in self.state.achieved_objectives:
                self.state.achieved_objectives.append(obj_key)

        self.state.physiology_state = phys_state_after

        # Deterministic Replay Snapshot Audit Log
        audit_entry = {
            "timestamp": timestamp,
            "node_id": self.state.current_node,
            "node_title": node.get("title", self.state.current_node),
            "selected_option": option_id,
            "selected_option_text": opt.get("text", option_id),
            "feedback": opt.get("feedback", ""),
            "semantic_mapping": semantic_mapping,
            "physiology_trigger": node.get("clinical_state", {}).get("physiology_triggers", {}),
            "physiology_effect": phys_effects,
            "physiology_state_before": phys_state_before,
            "physiology_state_after": phys_state_after,
            "objective_assessment_triggered": obj_triggered,
            "score_deltas_applied": scores_applied,
            "approved_evidence_used": ev_used
        }
        self.state.audit_log.append(audit_entry)

        # Advance Node
        self.state.current_node = opt["next_node"]

        return {
            "status": "SUCCESS",
            "feedback": opt.get("feedback"),
            "audit_entry": audit_entry
        }

    def export_session(self) -> Dict[str, Any]:
        return {
            "session_data": self.state.to_dict(),
            "export_metadata": {
                "exported_at": time.time(),
                "scenario_versions": self.scenario["versions"],
                "competency_mapping": self.scenario["educational_framework"]["competency_mapping"]
            }
        }
