import re
import sys
import os
from typing import Dict, Any, List

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from medical_entities import DISEASES, DRUGS, SYMPTOMS, EXAMS

def _build_ner_index() -> Dict[str, set]:
    """Builds a fast lookup index from the core entity dictionaries."""
    return {
        "Disease": {e.lower() for e in DISEASES},
        "Drug": {e.lower() for e in DRUGS},
        "Symptom": {e.lower() for e in SYMPTOMS},
        "Exam": {e.lower() for e in EXAMS},
    }

def extract_and_propose_links(scenario_json: Dict[str, Any]) -> Dict[str, List[Dict[str, str]]]:
    """
    Scans a scenario JSON for clinical text in decision_point and assessment nodes.
    Performs basic NER and proposes a list of Neo4j entities to link.
    
    IMPORTANT: This only *proposes* links. A human reviewer must accept them 
    in the Scenario Authoring Platform before they are saved to the JSON.
    
    Args:
        scenario_json: The full scenario JSON document.
        
    Returns:
        Dict mapping node_id -> List of proposed entities.
        Example: {"node_123": [{"label": "Drug", "name": "Aspirin"}]}
    """
    ner_index = _build_ner_index()
    proposed_links = {}
    
    for node in scenario_json.get("nodes", []):
        node_type = node.get("type", "")
        
        # We only care about linking clinical entities to nodes that represent clinical reasoning
        if node_type not in ["decision_point", "assessment"]:
            continue
            
        node_id = node.get("id")
        
        # Combine available text from the node for NER
        label_text = node.get("label", "")
        content = node.get("content", {})
        narrative = content.get("narrative", "")
        
        full_text = f"{label_text} {narrative}".lower()
        
        node_proposals = []
        for label, terms in ner_index.items():
            for term in terms:
                # Word boundary match to prevent "pea" matching "peanuts"
                if re.search(r'\b' + re.escape(term) + r'\b', full_text):
                    node_proposals.append({
                        "label": label,
                        "name": term.title() # Convert back to Title Case as stored in Neo4j
                    })
                    
        if node_proposals:
            # Deduplicate just in case
            unique_proposals = [dict(t) for t in {tuple(d.items()) for d in node_proposals}]
            proposed_links[node_id] = unique_proposals
            
    return proposed_links
