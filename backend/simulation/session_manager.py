import json
import os
from typing import Dict, Any, Optional
from .runtime_engine import SimulationRuntime, SessionState

class SessionManager:
    def __init__(self, sessions_dir: str = None):
        if sessions_dir is None:
            self.sessions_dir = os.path.join(os.path.dirname(__file__), "scenarios", "sessions")
        else:
            self.sessions_dir = sessions_dir
            
        os.makedirs(self.sessions_dir, exist_ok=True)
        # Store active runtimes in memory
        self.active_sessions: Dict[str, SimulationRuntime] = {}

    def start_session(self, scenario_json_path: str) -> SimulationRuntime:
        runtime = SimulationRuntime(scenario_json_path)
        
        # Enforce Runtime Safety: Reject non-approved scenarios
        gov = runtime.scenario.get("governance", {})
        if gov.get("validation_status") not in ["approved", "published"]:
            raise ValueError(f"Cannot load scenario. Status must be 'approved' or 'published'. Found: {gov.get('validation_status')}")
            
        self.active_sessions[runtime.state.session_id] = runtime
        return runtime

    def save_session(self, session_id: str):
        if session_id not in self.active_sessions:
            raise ValueError("Session not found in memory.")
        runtime = self.active_sessions[session_id]
        export_data = runtime.export_session()
        filepath = os.path.join(self.sessions_dir, f"{session_id}.json")
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(export_data, f, indent=2)
            
        # Analytics Hook (Isolated, Non-blocking)
        try:
            from .analytics import AnalyticsEngine
            # Initialize without holding a persistent connection
            ae = AnalyticsEngine()
            ae.try_ingest(export_data)
        except Exception as e:
            # Explicitly swallow analytics failures to guarantee runtime persistence safety
            pass

    def load_session(self, session_id: str, scenario_json_path: str) -> SimulationRuntime:
        filepath = os.path.join(self.sessions_dir, f"{session_id}.json")
        if not os.path.exists(filepath):
            raise FileNotFoundError("Session file not found.")
            
        with open(filepath, 'r', encoding='utf-8') as f:
            export_data = json.load(f)
            
        # Re-instantiate runtime
        runtime = SimulationRuntime(scenario_json_path)
        
        # Override state with loaded data
        state_data = export_data["session_data"]
        runtime.state.session_id = state_data["session_id"]
        runtime.state.scenario_id = state_data["scenario_id"]
        runtime.state.current_node = state_data["current_node"]
        runtime.state.cumulative_scores = state_data["cumulative_scores"]
        runtime.state.achieved_objectives = state_data["achieved_objectives"]
        runtime.state.physiology_state = state_data["physiology_state"]
        runtime.state.approved_evidence_used = state_data["approved_evidence_used"]
        runtime.state.audit_log = state_data["audit_log"]
        
        self.active_sessions[session_id] = runtime
        return runtime

    def replay_session(self, session_id: str) -> list:
        filepath = os.path.join(self.sessions_dir, f"{session_id}.json")
        if not os.path.exists(filepath):
            raise FileNotFoundError("Session file not found.")
        with open(filepath, 'r', encoding='utf-8') as f:
            export_data = json.load(f)
            
        return export_data["session_data"]["audit_log"]
