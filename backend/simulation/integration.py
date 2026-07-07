import os
from typing import Dict, List, Generator
from .session_manager import SessionManager
import re

# Initialize singleton components for the module
_session_manager = SessionManager()
from .semantic_mapper import SemanticMapper

from llm_interface import call_llm, call_llm_json

def _semantic_llm(system_prompt: str, user_prompt: str) -> str:
    return call_llm_json(user_prompt, max_tokens=256, temperature=0.0, system_prompt=system_prompt, retries=3)

_semantic_mapper = SemanticMapper(llm_callable=_semantic_llm)

def handle_graph_simulation_stream(question: str, history: List[Dict]) -> Generator:
    """
    Handles graph-based simulation routing.
    Yields data in the exact same format as the legacy engine.
    """
    from engine import SIMULATION_START_TERMS, _strip_accents
    q_norm = _strip_accents(question.lower())
    is_new = any(w in q_norm for w in SIMULATION_START_TERMS) and "end simulation" not in q_norm
    
    # Simple session retrieval based on history (for demo purposes)
    session_id = "demo_session"
    
    if is_new:
        scenario_path = os.path.join(os.path.dirname(__file__), "scenarios", "published", "acs_stemi_001.json")
        try:
            runtime = _session_manager.start_session(scenario_path)
        except Exception as e:
            yield {"type": "message", "data": f"Failed to start simulation: {e}"}
            return
            
        runtime.state.session_id = session_id
        _session_manager.active_sessions[session_id] = runtime
    else:
        if session_id not in _session_manager.active_sessions:
            yield "No active graph session. Please say 'start simulation'."
            return
        
        runtime = _session_manager.active_sessions[session_id]
        node_data = runtime.get_current_node_data()
        
        # Invoke Semantic Mapper
        mapping_result = _semantic_mapper.map_input(
            question=node_data.get("question", ""),
            options=node_data.get("options", {}),
            user_input=question
        )
        
        if mapping_result["status"] == "auto_select":
            try:
                result = runtime.select_option(mapping_result["option_id"], semantic_mapping=mapping_result)
                if result and result.get("feedback"):
                    feedback_msg = f"**Feedback:** {result['feedback']}\n\n"
                    for chunk in re.split(r'(\s+)', feedback_msg):
                        if chunk: yield chunk
            except Exception as e:
                yield f"Error selecting option: {e}"
                return
        elif mapping_result["status"] == "clarification_required":
            yield f"I found a possible match for Option {mapping_result['option_id']}. Please confirm if this is what you meant."
            return
        else:
            yield "Please select a valid option from the list."
            return

    # Once state is advanced or initialized, get the current node and format the Fact Contract
    node_data = runtime.get_current_node_data()
    
    if node_data.get("status") == "FINISHED":
        _session_manager.save_session(session_id)
        for chunk in re.split(r'(\s+)', "**Simulation Complete.** Generating Debrief Report...\n"):
            if chunk: yield chunk
            
        from .reporting import ReportGenerator
        export_data = runtime.export_session()
        generated_report = ReportGenerator.generate_trainee_report(export_data)
        
        yield {
            "type": "action",
            "data": {
                "action": "show_osce_report",
                "report": generated_report
            }
        }
        return

    # --- BUG 3 FIX: Emit explicit update_vitals action using physiology_engine format ---
    phys = runtime.state.physiology_state or {}
    hr = phys.get("hr", 0)
    sbp = phys.get("sbp", 0)
    dbp = phys.get("dbp", 0)
    spo2 = phys.get("spo2", 0)
    rr = phys.get("rr", 0)
    temp = phys.get("temp", 37.0)

    # Determine clinical status (same logic as physiology_engine.get_vitals_payload)
    if hr == 0 and sbp == 0:
        status = "ARREST"
    elif sbp < 90 or hr > 130 or spo2 < 88:
        status = "CRITICAL"
    elif sbp < 110 or hr > 110 or spo2 < 93:
        status = "UNSTABLE"
    else:
        status = "STABLE"

    yield {
        "type": "action",
        "data": {
            "action": "update_vitals",
            "vitals": {
                "hr": hr,
                "bp": f"{sbp}/{dbp}",
                "spo2": f"{spo2}%",
                "rr": rr,
                "temp": f"{temp}°C",
                "status": status
            },
            "text": f"[Vitals Updated] HR:{hr} BP:{sbp}/{dbp} SpO2:{spo2}% RR:{rr} Temp:{temp}°C | Status: {status}"
        }
    }

    # --- NEW: Process Evidence Assets ---
    evidence_assets = node_data.get("evidence_assets", [])
    for asset in evidence_assets:
        if asset.get("type") == "ecg" and asset.get("source") == "generator":
            from ecg_generator import generate_ecg_wave
            pattern = asset.get("pattern", "normal")
            ecg_data = generate_ecg_wave(pattern=pattern)
            yield {
                "type": "action",
                "data": {
                    "action": "show_chart",
                    "data": {"type": "ecg", "points": ecg_data},
                    "text": "📊 Clinical Evidence: ECG Acquired"
                }
            }
        elif asset.get("type") == "labs" and asset.get("source") == "generator":
            import random
            is_infarction = asset.get("context") == "infarction"
            trop_val = round(random.uniform(300.0, 950.0), 1) if is_infarction else round(random.uniform(2.0, 12.0), 1)
            ckmb_val = round(random.uniform(25.0, 60.0), 1) if is_infarction else round(random.uniform(1.0, 4.5), 1)
            hb_val = round(random.uniform(12.5, 15.5), 1)
            labs = [
                {"test": "Troponin I", "value": trop_val, "unit": "ng/L", "ref": "< 14", "status": "HIGH" if trop_val > 14 else "NORMAL"},
                {"test": "CK-MB", "value": ckmb_val, "unit": "ng/mL", "ref": "< 5.0", "status": "HIGH" if ckmb_val > 5.0 else "NORMAL"},
                {"test": "Creatinine", "value": round(random.uniform(0.8, 1.2), 1), "unit": "mg/dL", "ref": "0.7 - 1.3", "status": "NORMAL"},
                {"test": "Potassium", "value": round(random.uniform(3.6, 4.8), 1), "unit": "mmol/L", "ref": "3.5 - 5.1", "status": "NORMAL"},
                {"test": "Hemoglobin", "value": hb_val, "unit": "g/dL", "ref": "13.5 - 17.5", "status": "NORMAL"}
            ]
            yield {
                "type": "action",
                "data": {
                    "action": "show_labs",
                    "data": labs,
                    "text": "🧪 Clinical Evidence: Laboratory Results"
                }
            }
        elif asset.get("type") == "image" and asset.get("source") == "catalog":
            from simulation.media_catalog import resolve_asset
            resolved = resolve_asset(asset.get("id"))
            if resolved:
                yield {
                    "type": "action",
                    "data": {
                        "action": "show_image",
                        "url": resolved["url"],
                        "text": f"📷 Clinical Evidence: Image Acquired ({asset.get('id')})"
                    }
                }

    # --- BUG 2 FIX: Build fact_contract and yield structured simulation_node action ---
    available_options = {k: v["text"] for k, v in node_data.get("options", {}).items()}
    pending_question = node_data.get("question", "What is your next step?")

    # 3. Load approved vignette and stream instantly
    approved_vignette = node_data.get("clinical_state", {}).get("approved_vignette")
    if not approved_vignette:
        print("[ERROR] Governance Violation: approved_vignette is missing from the scenario node.")
        yield {"type": "error", "content": "CRITICAL: The clinical scenario is missing pre-approved vignette content. Runtime content generation is prohibited."}
        return
        
    vitals_text = f"**Vitals:** HR:{hr} BP:{sbp}/{dbp} SpO2:{spo2}% RR:{rr} Temp:{temp}°C"
    rendered_text = f"{approved_vignette}\n\n{vitals_text}"
    
    # Simulate streaming UX by chunking the text
    chunks = re.split(r'(\s+)', rendered_text)
    for chunk in chunks:
        if chunk:
            yield chunk
    
    # Yield structured simulation_node action (NOT a bare string)
    yield {
        "type": "action",
        "data": {
            "action": "simulation_node",
            "narrative": "",
            "question": pending_question,
            "options": available_options,
            "node_id": runtime.state.current_node,
            "scenario_title": runtime.scenario["title"],
            "session_id": runtime.state.session_id,
            "text": rendered_text
        }
    }

