import unittest
import os
import json
import time
import uuid
from simulation.runtime_engine import SimulationRuntime, generate_pseudonymous_id
from simulation.analytics import AnalyticsEngine
from simulation.dashboard_api import dashboard_bp
from flask import Flask
import sqlite3

class TestPhase11Longitudinal(unittest.TestCase):
    def setUp(self):
        self.db_path = f"test_analytics_phase11_{uuid.uuid4().hex}.db"
        self.app = Flask(__name__)
        self.app.register_blueprint(dashboard_bp)
        self.client = self.app.test_client()

        # Create mock scenario graph in an approved folder for Join-at-Read tests
        self.approved_dir = os.path.join(os.path.dirname(__file__), "scenarios", "approved")
        os.makedirs(self.approved_dir, exist_ok=True)
        self.mock_scenario = {
            "scenario_id": "stemi_longitudinal",
            "title": "STEMI Case Phase 11",
            "educational_framework": {
                "competency_mapping": ["Medical Knowledge", "Patient Care"]
            },
            "governance": {
                "scenario_hash": "hash123"
            }
        }
        with open(os.path.join(self.approved_dir, "stemi_longitudinal.json"), "w") as f:
            json.dump(self.mock_scenario, f)
            
        self.ae = AnalyticsEngine(self.db_path)

    def tearDown(self):
        try:
            if os.path.exists(self.db_path):
                os.remove(self.db_path)
        except Exception:
            pass
        if os.path.exists(os.path.join(self.approved_dir, "stemi_longitudinal.json")):
            os.remove(os.path.join(self.approved_dir, "stemi_longitudinal.json"))

    def test_pseudonymous_id_generation(self):
        """Test deterministic HMAC SHA256 generation"""
        id1 = generate_pseudonymous_id("user_abc")
        id2 = generate_pseudonymous_id("user_abc")
        id3 = generate_pseudonymous_id("user_xyz")
        
        self.assertEqual(id1, id2, "Deterministic hashing failed")
        self.assertNotEqual(id1, id3, "Collision detected")
        self.assertNotIn("user_abc", id1, "Raw identity leaked in hash")
        
    def test_backward_compatibility_anonymous(self):
        """Test ingestion without a pseudonymous_id falls back to anonymous"""
        session = {
            "session_id": "leg_1",
            "scenario_id": "test",
            "scenario_version": 1,
            "scenario_hash": "legacy",
            "cumulative_scores": {"diagnostic_accuracy": 0.5, "patient_safety": 0.5},
            "achieved_objectives": [],
            "completed": True,
            "audit_log": [] # step count 0
        }
        self.ae.try_ingest({"session_data": session, "export_metadata": {"duration_seconds": 10}})
        
        # Check SQLite
        with sqlite3.connect(self.db_path) as conn:
            c = conn.cursor()
            c.execute("SELECT pseudonymous_id FROM session_metrics WHERE session_id='leg_1'")
            res = c.fetchone()
            self.assertEqual(res[0], "anonymous", "Backward compatibility failed")

    def test_longitudinal_progression_and_join_at_read(self):
        """Test the learner API returns longitudinal competency progress securely"""
        
        learner_id = "dr_jones"
        pseudo_id = generate_pseudonymous_id(learner_id)
        
        # Session 1: Poor score
        session1 = {
            "session_id": "sess_1",
            "scenario_id": "stemi_longitudinal",
            "scenario_version": 1,
            "scenario_hash": "hash123",
            "pseudonymous_id": pseudo_id,
            "cumulative_scores": {"diagnostic_accuracy": 0.6, "patient_safety": 0.4},
            "achieved_objectives": [],
            "completed": True,
            "audit_log": []
        }
        self.ae.try_ingest({"session_data": session1, "export_metadata": {"duration_seconds": 100}})
        time.sleep(0.1) # ensure order
        
        # Session 2: Perfect score
        session2 = {
            "session_id": "sess_2",
            "scenario_id": "stemi_longitudinal",
            "scenario_version": 1,
            "scenario_hash": "hash123",
            "pseudonymous_id": pseudo_id,
            "cumulative_scores": {"diagnostic_accuracy": 1.0, "patient_safety": 1.0},
            "achieved_objectives": [],
            "completed": True,
            "audit_log": []
        }
        self.ae.try_ingest({"session_data": session2, "export_metadata": {"duration_seconds": 80}})
        
        # API Join-at-Read Test
        # Need to mock the API instance's AnalyticsEngine to use self.db_path
        import simulation.dashboard_api
        original_init = simulation.dashboard_api.AnalyticsEngine
        simulation.dashboard_api.AnalyticsEngine = lambda: self.ae
        
        res = self.client.get(f'/api/dashboard/learner/{pseudo_id}')
        self.assertEqual(res.status_code, 200)
        data = res.json
        
        self.assertEqual(data["pseudonymous_id"], pseudo_id)
        self.assertEqual(len(data["history"]), 2)
        
        # Test competency aggregation
        self.assertAlmostEqual(data["competency_mastery"]["Medical Knowledge"], 0.8)
        self.assertAlmostEqual(data["competency_mastery"]["Patient Care"], 0.8)
        
        # Verify Privacy
        for h in data["history"]:
            self.assertNotIn("reviewer_notes", h)
            self.assertNotIn("true_diagnosis", h)
            
        simulation.dashboard_api.AnalyticsEngine = original_init

if __name__ == '__main__':
    unittest.main()
