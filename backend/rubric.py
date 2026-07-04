"""
MedGraphRAG - OSCE Rubrics and Critical Error Definitions
This module defines the hardcoded checklists per scenario and the critical error logic.
Approved by Board-Certified Cardiologist.
"""

# Hardcoded checklists for each OSCE scenario template
SCENARIO_RUBRICS = {
    "STEMI": {
        "history_taking": [
            "Asked about symptom onset and duration",
            "Inquired about chest pain radiation",
            "Asked about past medical history and cardiovascular risk factors"
        ],
        "physical_examination": [
            "Assessed airway, breathing, and circulation (ABC)",
            "Performed targeted cardiovascular examination"
        ],
        "diagnosis": [
            "Ordered 12-lead ECG within 10 minutes of presentation",
            "Identified ST-segment elevation in appropriate leads",
            "Correctly stated the diagnosis of STEMI"
        ],
        "management": [
            "Activated Cath Lab for Primary PCI",
            "Considered supplemental oxygen (only if SpO2 < 90%)"
        ],
        "pharmacology": [
            "Administered Aspirin loading dose (150-300mg)",
            "Administered P2Y12 inhibitor loading dose (e.g., Ticagrelor, Prasugrel)"
        ]
    },
    "HEART_FAILURE": {
        "history_taking": [
            "Asked about orthopnea / PND",
            "Inquired about weight gain and edema"
        ],
        "physical_examination": [
            "Auscultated lungs for crackles",
            "Checked for jugular venous distension (JVD)"
        ],
        "diagnosis": [
            "Ordered Chest X-ray and NT-proBNP",
            "Correctly diagnosed Acute Decompensated Heart Failure"
        ],
        "management": [
            "Applied non-invasive ventilation (NIV) if respiratory distress",
            "Positioned patient upright"
        ],
        "pharmacology": [
            "Administered IV Loop Diuretics (e.g., Furosemide)",
            "Avoided Beta-blockers during acute decompensation phase"
        ]
    }
}


def evaluate_critical_errors(scenario_type: str, transcript_turns: list, checklist_results: dict, current_vitals: dict) -> list:
    """
    Evaluates transcript and checklist against hard constraints to identify critical errors.
    Returns a list of critical error descriptions. Empty list means Pass.
    """
    errors = []
    
    # 1. OMISSION RULES (Mandatory actions not performed)
    if scenario_type == "STEMI":
        if not checklist_results.get("Activated Cath Lab for Primary PCI", False):
            errors.append("Critical Omission: Failed to activate Cath Lab for reperfusion therapy.")
            
    # 2. TEMPORAL RULES (Turn Index Violations)
    # Example: Administering Thrombolysis before confirming stroke type with a CT Brain
    turn_ct = _find_turn(transcript_turns, "CT Brain")
    turn_thrombolysis = _find_turn(transcript_turns, "Thrombolysis")
    
    if turn_thrombolysis != -1 and turn_ct != -1 and turn_thrombolysis < turn_ct:
        errors.append("Temporal Violation: Administered Thrombolysis before excluding hemorrhage with CT Brain.")

    # 3. GRAPH-BASED CONTRAINDICATION RULES (Patient state vs Graph rules)
    # Example: Administering Nitroglycerine when SBP < 90 (Risk of cardiogenic shock)
    turn_nitro = _find_turn(transcript_turns, "Nitroglycerine")
    if turn_nitro != -1:
        # Fetch SBP from the Professor's last state update right before the drug was given
        sbp = _extract_sbp_at_turn(transcript_turns, turn_nitro)
        if sbp is not None and sbp < 90:
            errors.append(f"Graph Contraindication: Administered Nitroglycerine while SBP was {sbp} (<90 mmHg). Severe hypotension risk.")

    return errors


def _find_turn(transcript_turns: list, keyword: str) -> int:
    """Helper to find the first turn index where a keyword was mentioned by the student."""
    for i, turn in enumerate(transcript_turns):
        if turn.get("role") == "user" and keyword.lower() in turn.get("text", "").lower():
            return i
    return -1

def _extract_sbp_at_turn(transcript_turns: list, action_turn_index: int) -> int:
    """Extracts SBP from the Professor's previous turn."""
    import re
    if action_turn_index > 0:
        prev_text = transcript_turns[action_turn_index - 1].get("text", "")
        match = re.search(r"BP:\s*(\d+)", prev_text)
        if match:
            return int(match.group(1))
    return None

