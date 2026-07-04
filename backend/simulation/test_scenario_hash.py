import unittest
import copy
from simulation.expert_api import compute_scenario_hash

class TestScenarioHash(unittest.TestCase):
    def setUp(self):
        self.base_scenario = {
            "scenario_id": "test_01",
            "start_node": "n1",
            "educational_framework": {
                "competency_mapping": ["c1", "c2"]
            },
            "governance": {
                "validation_status": "draft",
                "clinical_review": {
                    "timestamp": 123456789
                }
            },
            "nodes": {
                "n1": {
                    "text": "Patient arrives",
                    "options": {
                        "opt1": {
                            "text": "Give Aspirin",
                            "next_node": "n2",
                            "scoring": {"diagnostic_accuracy": 10},
                            "evidence_pathways": {
                                "ev1": {
                                    "source_type": "guideline",
                                    "approval_status": "approved"
                                }
                            }
                        }
                    }
                }
            }
        }
        
    def test_identical_hash(self):
        """1. Same scenario produces identical hash."""
        hash1 = compute_scenario_hash(self.base_scenario)
        hash2 = compute_scenario_hash(self.base_scenario)
        self.assertEqual(hash1, hash2)
        
    def test_structural_change(self):
        """2. Structural scenario changes modify hash."""
        hash1 = compute_scenario_hash(self.base_scenario)
        
        mod_scenario = copy.deepcopy(self.base_scenario)
        mod_scenario["nodes"]["n1"]["options"]["opt1"]["scoring"]["diagnostic_accuracy"] = 20
        hash2 = compute_scenario_hash(mod_scenario)
        
        self.assertNotEqual(hash1, hash2)
        
    def test_timestamp_changes_ignored(self):
        """3. Timestamp changes do not modify hash."""
        hash1 = compute_scenario_hash(self.base_scenario)
        
        mod_scenario = copy.deepcopy(self.base_scenario)
        mod_scenario["governance"]["clinical_review"]["timestamp"] = 999999999
        hash2 = compute_scenario_hash(mod_scenario)
        
        self.assertEqual(hash1, hash2)
        
    def test_runtime_metadata_ignored(self):
        """4. Runtime metadata changes do not modify hash."""
        hash1 = compute_scenario_hash(self.base_scenario)
        
        mod_scenario = copy.deepcopy(self.base_scenario)
        # Change the approval status in evidence, which is stripped
        mod_scenario["nodes"]["n1"]["options"]["opt1"]["evidence_pathways"]["ev1"]["approval_status"] = "rejected"
        hash2 = compute_scenario_hash(mod_scenario)
        
        self.assertEqual(hash1, hash2)
        
    def test_historical_sessions_preserve_hash(self):
        """5. Historical sessions preserve original scenario_hash."""
        # This is more of an integration behavior, but we can verify that 
        # the analytics schema defaults to 'legacy' correctly.
        from simulation.analytics import AnalyticsEngine
        import tempfile
        import os
        
        db_fd, db_path = tempfile.mkstemp()
        engine = AnalyticsEngine(db_path=db_path)
        
        legacy_export = {
            "session_data": {
                "session_id": "legacy_session",
                "scenario_id": "stemi_01",
                # no scenario_hash
                "current_node": "END"
            },
            "export_metadata": {"exported_at": 100}
        }
        
        engine.try_ingest(legacy_export)
        
        import sqlite3
        with sqlite3.connect(db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT scenario_hash FROM session_metrics WHERE session_id = 'legacy_session'")
            row = cursor.fetchone()
            self.assertEqual(row[0], "legacy")
            
        os.close(db_fd)
        try:
            os.unlink(db_path)
        except:
            pass

if __name__ == '__main__':
    unittest.main()
