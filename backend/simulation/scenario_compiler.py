import json
import uuid
from typing import Dict, Any, List

def build_deterministic_skeleton(steps: int = 12) -> Dict[str, Any]:
    """
    Builds a deterministic 12-step Graph Skeleton.
    Includes:
    - A main "happy path" (steps 1 through 10) leading to a success outcome.
    - At least one branch leading to a failure outcome.
    """
    nodes = {}
    
    # 1. Start Node
    nodes["start"] = {
        "id": "start",
        "type": "start",
        "question": "",
        "clinical_state": {"patient_status": ""},
        "options": {
            "opt_proceed": {
                "text": "Proceed to initial assessment",
                "next_node": "n1",
                "is_correct": True,
                "scoring": {
                    "diagnostic_accuracy": 0, "patient_safety": 0, "guideline_adherence": 0,
                    "resource_utilization": 0, "time_to_intervention": 0, "communication": 0
                }
            }
        }
    }
    
    # 2. Main linear path (n1 to n10)
    for i in range(1, 11):
        node_id = f"n{i}"
        next_id = f"n{i+1}" if i < 10 else "outcome_success"
        
        nodes[node_id] = {
            "id": node_id,
            "type": "clinical",
            "question": "",
            "clinical_state": {"patient_status": ""},
            "options": {
                "opt_correct": {
                    "text": "",
                    "next_node": next_id,
                    "is_correct": True,
                    "scoring": {
                        "diagnostic_accuracy": 10, "patient_safety": 10, "guideline_adherence": 10,
                        "resource_utilization": 10, "time_to_intervention": 10, "communication": 10
                    }
                }
            }
        }
        
    # 3. Add a critical decision branch at n4
    nodes["n4"]["options"]["opt_incorrect_critical"] = {
        "text": "",
        "next_node": "n_fail_path",
        "is_correct": False,
        "scoring": {
            "diagnostic_accuracy": 0, "patient_safety": -10, "guideline_adherence": -10,
            "resource_utilization": 0, "time_to_intervention": -10, "communication": 0
        }
    }
    
    # 4. Failure Path Node
    nodes["n_fail_path"] = {
        "id": "n_fail_path",
        "type": "clinical",
        "question": "",
        "clinical_state": {"patient_status": "Deteriorating"},
        "options": {
            "opt_proceed_fail": {
                "text": "Acknowledge deterioration",
                "next_node": "outcome_failure",
                "is_correct": False,
                "scoring": {k: 0 for k in ["diagnostic_accuracy", "patient_safety", "guideline_adherence", "resource_utilization", "time_to_intervention", "communication"]}
            }
        }
    }
    
    # 5. Outcomes
    nodes["outcome_success"] = {
        "id": "outcome_success",
        "type": "outcome",
        "question": "Scenario Complete: Success",
        "clinical_state": {"patient_status": "Stabilized"},
        "options": {
            "opt_end": {
                "text": "End Scenario",
                "next_node": "END",
                "is_correct": True,
                "scoring": {k: 0 for k in ["diagnostic_accuracy", "patient_safety", "guideline_adherence", "resource_utilization", "time_to_intervention", "communication"]}
            }
        }
    }
    
    nodes["outcome_failure"] = {
        "id": "outcome_failure",
        "type": "outcome",
        "question": "Scenario Complete: Failure",
        "clinical_state": {"patient_status": "Critical/Adverse Event"},
        "options": {
            "opt_end": {
                "text": "End Scenario",
                "next_node": "END",
                "is_correct": True,
                "scoring": {k: 0 for k in ["diagnostic_accuracy", "patient_safety", "guideline_adherence", "resource_utilization", "time_to_intervention", "communication"]}
            }
        }
    }

    return {
        "start_node": "start",
        "nodes": nodes
    }

class ScenarioCompiler:
    def __init__(self, blueprint_md: str, constraint_package: Dict[str, Any], brief: Any):
        self.blueprint_md = blueprint_md
        self.constraint_package = constraint_package
        self.brief = brief

    def compile(self) -> Dict[str, Any]:
        """
        1. Generate Skeleton
        2. LLM Content Population
        3. Policy Enforcement (Evidence & Competency)
        4. Validation
        """
        skeleton = build_deterministic_skeleton()
        populated_nodes = self._populate_content_via_llm(skeleton)
        final_nodes = self._enforce_policies(populated_nodes)
        
        return {
            "start_node": skeleton["start_node"],
            "nodes": final_nodes
        }

    def _populate_content_via_llm(self, skeleton: Dict[str, Any]) -> Dict[str, Any]:
        from llm_interface import call_llm_json
        
        # Prepare a slim version of the skeleton to save tokens, only asking LLM to fill strings
        nodes_to_fill = {}
        for nid, n in skeleton["nodes"].items():
            opts_to_fill = {oid: {"text": ""} for oid in n["options"].keys()}
            nodes_to_fill[nid] = {
                "question": "",
                "clinical_state": {"patient_status": ""},
                "options": opts_to_fill
            }

        sys_prompt = "You are a clinical content populator for MedGraphRAG."
        prompt = f"""
        Blueprint: {self.blueprint_md}
        Disease: {self.brief.disease}
        Audience: {self.brief.audience}
        
        Below is a Graph Skeleton. Populate ALL empty string fields (`question`, `patient_status`, and option `text`) with realistic clinical content derived from the Blueprint.
        
        Skeleton to populate:
        {json.dumps(nodes_to_fill, indent=2)}
        
        Return ONLY valid JSON with the EXACT same structure but populated strings.
        """
        
        response_str = call_llm_json(prompt, max_tokens=4000, system_prompt=sys_prompt)
        try:
            filled_data = json.loads(response_str)
        except Exception:
            # Fallback to empty strings if LLM fails
            filled_data = nodes_to_fill
            
        # Merge filled data back into full skeleton
        populated = json.loads(json.dumps(skeleton["nodes"])) # deep copy
        for nid, filled_n in filled_data.items():
            if nid in populated:
                populated[nid]["question"] = filled_n.get("question", populated[nid]["question"])
                if "clinical_state" in filled_n:
                    populated[nid]["clinical_state"]["patient_status"] = filled_n["clinical_state"].get("patient_status", "")
                
                for oid, filled_opt in filled_n.get("options", {}).items():
                    if oid in populated[nid]["options"]:
                        populated[nid]["options"][oid]["text"] = filled_opt.get("text", "")
        
        return populated

    def _enforce_policies(self, nodes: Dict[str, Any]) -> Dict[str, Any]:
        """
        Evidence policy: Never hallucinate evidence assets. If none, asset_status = missing.
        Competency policy: Use mapped competency from brief.
        """
        # Extract valid assets from constraints
        valid_assets = self.constraint_package.get("evidence_assets", [])
        asset_map = {a["id"]: a for a in valid_assets if "id" in a}
        
        # Default competency fallback
        default_competency = self.brief.competencies[0] if getattr(self.brief, "competencies", None) else "general_medical_knowledge"
        
        for nid, node in nodes.items():
            # Apply Competency
            node["competency"] = default_competency
            
            # Apply Evidence Asset Policy
            if "evidence_assets" not in node:
                node["evidence_assets"] = []
                
            validated_assets = []
            for asset in node.get("evidence_assets", []):
                if asset.get("id") in asset_map:
                    validated_assets.append(asset)
                else:
                    # Missing asset fallback
                    validated_assets.append({
                        "id": f"missing_{uuid.uuid4().hex[:6]}",
                        "type": "missing",
                        "source": "unknown",
                        "asset_status": "missing",
                        "evidence_required": True
                    })
            node["evidence_assets"] = validated_assets
            
        return nodes
