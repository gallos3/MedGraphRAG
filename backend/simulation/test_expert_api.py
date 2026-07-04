import unittest
import os
import json
import tempfile
import sys
from flask import Flask

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from simulation.expert_api import expert_bp, DRAFT_DIR, APPROVED_DIR, EVIDENCE_DIR

class TestExpertAPI(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.register_blueprint(expert_bp)
        self.client = self.app.test_client()
        
        self.test_id = "test_scenario_123"
        self.draft_path = os.path.join(DRAFT_DIR, f"{self.test_id}.json")
        self.approved_path = os.path.join(APPROVED_DIR, f"{self.test_id}.json")
        self.evidence_path = os.path.join(EVIDENCE_DIR, f"{self.test_id}_evidence.json")
        
        # Ensure dirs exist
        os.makedirs(DRAFT_DIR, exist_ok=True)
        os.makedirs(APPROVED_DIR, exist_ok=True)
        os.makedirs(EVIDENCE_DIR, exist_ok=True)
        
        # Clean up any old tests
        if os.path.exists(self.draft_path): os.remove(self.draft_path)
        if os.path.exists(self.approved_path): os.remove(self.approved_path)
        
        # Create a mock valid draft scenario
        self.mock_scenario = {
            "scenario_id": self.test_id,
            "versions": {"scenario_version": "1.0", "guideline_version": "2024", "review_version": "1.0"},
            "title": "Test Case",
            "governance": {
                "validation_status": "draft",
                "clinical_review": {"reviewer": "", "status": "pending", "timestamp": ""},
                "evidence_review": {"reviewer": "", "status": "pending", "timestamp": ""},
                "approval_history": []
            },
            "ground_truth": {"true_diagnosis": "x", "disease_severity": "y", "culprit_lesion": "z", "hidden_findings": "w"},
            "educational_framework": {"learning_objectives": [], "competency_mapping": {}},
            "start_node": "n1",
            "nodes": {
                "n1": {
                    "clinical_state": {"patient_status": "ok", "physiology_triggers": {}},
                    "question": "test?",
                    "options": {
                        "A": {
                            "text": "test",
                            "next_node": "END",
                            "scoring": {
                                "patient_safety": 1,
                                "diagnostic_accuracy": 1,
                                "communication": 1,
                                "resource_utilization": 1,
                                "time_to_intervention": 1,
                                "guideline_adherence": 1
                            },
                            "evidence_pathways": {
                                "p1": {"source_type": "ESC", "guideline": "x", "passage_id": "y", "evidence_level": "z", "rationale": "r", "approval_status": "draft"}
                            }
                        }
                    }
                }
            }
        }
        with open(self.draft_path, 'w', encoding='utf-8') as f:
            json.dump(self.mock_scenario, f)
            
        with open(self.evidence_path, 'w', encoding='utf-8') as f:
            json.dump({"test": "evidence"}, f)

    def tearDown(self):
        if os.path.exists(self.draft_path): os.remove(self.draft_path)
        if os.path.exists(self.approved_path): os.remove(self.approved_path)
        if os.path.exists(self.evidence_path): os.remove(self.evidence_path)

    def test_list_drafts(self):
        res = self.client.get('/api/expert/drafts')
        self.assertEqual(res.status_code, 200)
        self.assertTrue(any(d["id"] == self.test_id for d in res.json["drafts"]))

    def test_get_draft_with_evidence(self):
        res = self.client.get(f'/api/expert/drafts/{self.test_id}')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json["scenario"]["scenario_id"], self.test_id)
        self.assertIsNotNone(res.json["evidence_report"])

    def test_update_pathway_status(self):
        payload = {"node_id": "n1", "option_id": "A", "pathway_id": "p1", "status": "approved"}
        res = self.client.patch(f'/api/expert/drafts/{self.test_id}/pathway', json=payload)
        self.assertEqual(res.status_code, 200)
        
        # Verify on disk
        with open(self.draft_path, 'r') as f:
            data = json.load(f)
        self.assertEqual(data["nodes"]["n1"]["options"]["A"]["evidence_pathways"]["p1"]["approval_status"], "approved")

    def test_approve_fails_if_no_approved_pathways(self):
        res = self.client.post(f'/api/expert/drafts/{self.test_id}/approve', json={"reviewer_name": "Dr. Smith"})
        self.assertEqual(res.status_code, 400)
        self.assertIn("at least one approved evidence pathway", res.json["error"])

    def test_approve_success_moves_file(self):
        # Approve the pathway first
        self.client.patch(f'/api/expert/drafts/{self.test_id}/pathway', 
                         json={"node_id": "n1", "option_id": "A", "pathway_id": "p1", "status": "approved"})
                         
        # Approve scenario
        res = self.client.post(f'/api/expert/drafts/{self.test_id}/approve', json={"reviewer_name": "Dr. Smith"})
        self.assertEqual(res.status_code, 200)
        
        # Check files
        self.assertFalse(os.path.exists(self.draft_path))
        self.assertTrue(os.path.exists(self.approved_path))
        
        # Check metadata
        with open(self.approved_path, 'r') as f:
            data = json.load(f)
        self.assertEqual(data["governance"]["validation_status"], "approved")
        self.assertEqual(data["governance"]["clinical_review"]["reviewer"], "Dr. Smith")
        self.assertEqual(data["governance"]["hash_algorithm"], "SHA-256")
        self.assertIn("hash_created_at", data["governance"])
        self.assertIn("scenario_hash", data["governance"])

if __name__ == '__main__':
    unittest.main()
