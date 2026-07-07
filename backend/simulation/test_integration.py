import unittest
import os
import json
import uuid
import sys

# Ensure backend path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from simulation.runtime_engine import SimulationRuntime
from simulation.session_manager import SessionManager
from simulation.narrative_stylist import FactContractValidator, NarrativeStylist
from simulation.reporting import ReportGenerator
import physiology_engine

class TestIntegration(unittest.TestCase):
    def setUp(self):
        self.approved_path = os.path.join(os.path.dirname(__file__), "scenarios", "published", "acs_stemi_001.json")
        self.draft_path = os.path.join(os.path.dirname(__file__), "scenarios", "drafts", "acs_nstemi_001.json")
        self.session_dir = os.path.join(os.path.dirname(__file__), "scenarios", "sessions")
        os.makedirs(os.path.dirname(self.draft_path), exist_ok=True)
        os.makedirs(self.session_dir, exist_ok=True)
        
        # Create a draft scenario
        with open(self.approved_path, 'r', encoding='utf-8') as f:
            draft_data = json.load(f)
            draft_data["governance"]["validation_status"] = "draft"
        with open(self.draft_path, 'w', encoding='utf-8') as f:
            json.dump(draft_data, f)
            
        self.manager = SessionManager(sessions_dir=self.session_dir)

    def test_block_draft_scenario(self):
        with self.assertRaises(ValueError) as context:
            self.manager.start_session(self.draft_path)
        self.assertIn("must be 'approved'", str(context.exception))

    def test_load_approved_and_traverse(self):
        runtime = self.manager.start_session(self.approved_path)
        self.assertEqual(runtime.state.current_node, "n1")
        
        # Check initial physiology (from stemi_onset trigger)
        phys = runtime.state.physiology_state
        self.assertIn("hr", phys)
        self.assertIn("sbp", phys)

        # Select option A
        result = runtime.select_option("A")
        self.assertEqual(result["status"], "SUCCESS")
        
        # Check traversal
        self.assertEqual(runtime.state.current_node, "END")
        
        # Check audit log (Replay)
        audit_log = runtime.state.audit_log
        self.assertEqual(len(audit_log), 1)
        self.assertEqual(audit_log[0]["selected_option"], "A")
        self.assertEqual(audit_log[0]["physiology_effect"]["treatment"], "aspirin_300mg")
        
        # Check Physiology Replay Snapshot
        self.assertIn("hr", audit_log[0]["physiology_state_before"])
        self.assertIn("hr", audit_log[0]["physiology_state_after"])

    def test_session_persistence_and_replay(self):
        runtime = self.manager.start_session(self.approved_path)
        session_id = runtime.state.session_id
        
        runtime.select_option("A")
        self.manager.save_session(session_id)
        
        # Reload
        reloaded = self.manager.load_session(session_id, self.approved_path)
        self.assertEqual(reloaded.state.current_node, "END")
        
        # Replay direct fetch
        audit = self.manager.replay_session(session_id)
        self.assertEqual(len(audit), 1)

    def test_narrative_rendering_and_fact_contract(self):
        runtime = self.manager.start_session(self.approved_path)
        
        # Construct fact contract
        node_data = runtime.get_current_node_data()
        fact_contract = {
            "context": {"scenario_title": "Test", "node_id": "n1"},
            "patient_vitals_snapshot": runtime.state.physiology_state,
            "approved_clinical_facts": ["Test fact"],
            "approved_evidence_context": [],
            "pending_question": "Next step?",
            "available_options": {"A": "Do this"}
        }
        
        # Validation should pass
        self.assertTrue(FactContractValidator.validate(fact_contract))
        
        # Narrative rendering
        stylist = NarrativeStylist(llm_callable=lambda sys, usr: "Mock Narrative Response")
        response = stylist.render(fact_contract)
        self.assertEqual(response, "Mock Narrative Response")
        
        # Inject leakage
        fact_contract["ground_truth"] = "leak"
        with self.assertRaises(Exception) as ctx:
            stylist.render(fact_contract)
        self.assertIn("CRITICAL LEAK", str(ctx.exception))

if __name__ == '__main__':
    unittest.main()
