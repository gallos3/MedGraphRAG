import unittest
import os
import sqlite3
import tempfile
import time
import sys
import copy

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from simulation.analytics import AnalyticsEngine

class TestAnalyticsFoundation(unittest.TestCase):
    def setUp(self):
        self.db_fd, self.db_path = tempfile.mkstemp()
        self.engine = AnalyticsEngine(db_path=self.db_path)
        
        self.base_export = {
            "session_data": {
                "session_id": "test_1",
                "scenario_id": "stemi_01",
                "scenario_version": 1,
                "current_node": "END",
                "cumulative_scores": {
                    "diagnostic_accuracy": 10.0,
                    "patient_safety": 5.0,
                    "time_to_intervention": 2.0
                },
                "audit_log": [
                    {"timestamp": 1000},
                    {"timestamp": 1050}
                ]
            },
            "export_metadata": {
                "exported_at": 2000
            }
        }

    def tearDown(self):
        os.close(self.db_fd)
        try:
            os.unlink(self.db_path)
        except PermissionError:
            pass # Windows locks files sometimes if sqlite connections are garbage-collected late

    def test_schema_versioning(self):
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT schema_version, created_at, last_migration FROM analytics_metadata")
            row = cursor.fetchone()
            self.assertIsNotNone(row)
            self.assertEqual(row[0], "1.0")

    def test_idempotent_ingestion(self):
        # Ingest once
        self.assertTrue(self.engine.try_ingest(self.base_export))
        
        # Ingest again
        self.assertTrue(self.engine.try_ingest(self.base_export))
        
        # Verify only 1 row exists
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM session_metrics WHERE session_id = 'test_1'")
            self.assertEqual(cursor.fetchone()[0], 1)
            
        # Verify cohort total is 1
        agg = self.engine.get_cohort_aggregation("stemi_01")
        self.assertEqual(agg["total_sessions"], 1)

    def test_sensitive_fields_not_ingested(self):
        # Inject poison
        poisoned_export = copy.deepcopy(self.base_export)
        poisoned_export["session_data"]["ground_truth"] = {"true_diagnosis": "SECRETS!"}
        poisoned_export["session_data"]["reviewer_notes"] = "Failed."
        poisoned_export["session_data"]["narrative_feedback"] = "Bad."
        poisoned_export["export_metadata"]["clinical_review"] = "CONFIDENTIAL"
        
        self.assertTrue(self.engine.try_ingest(poisoned_export))
        
        # Verify the database physically doesn't have the columns or data
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("PRAGMA table_info(session_metrics)")
            columns = [info[1] for info in cursor.fetchall()]
            
            # Assert schema whitelist
            self.assertNotIn("ground_truth", columns)
            self.assertNotIn("reviewer_notes", columns)
            self.assertNotIn("narrative_feedback", columns)
            self.assertNotIn("clinical_review", columns)
            
            # Assert strings do not exist in the DB file raw text
            # A bit overkill but we can read the raw DB
            with open(self.db_path, "rb") as f:
                raw_db = f.read()
                self.assertNotIn(b"SECRETS!", raw_db)
                self.assertNotIn(b"CONFIDENTIAL", raw_db)

    def test_cohort_aggregation_accuracy(self):
        # Ingest 3 sessions
        for i in range(3):
            exp = copy.deepcopy(self.base_export)
            exp["session_data"]["session_id"] = f"test_{i}"
            exp["session_data"]["cumulative_scores"]["diagnostic_accuracy"] = 10.0 * (i + 1) # 10, 20, 30
            self.engine.try_ingest(exp)
            
        agg = self.engine.get_cohort_aggregation("stemi_01")
        self.assertEqual(agg["total_sessions"], 3)
        self.assertEqual(agg["completed_sessions"], 3)
        # Avg of 10, 20, 30 is 20
        self.assertEqual(agg["avg_diagnostic_accuracy"], 20.0)
        self.assertEqual(agg["avg_duration_seconds"], 50.0) # 1050 - 1000

    def test_deleted_session_handling(self):
        # Ingest 2
        for i in range(2):
            exp = copy.deepcopy(self.base_export)
            exp["session_data"]["session_id"] = f"test_{i}"
            self.engine.try_ingest(exp)
            
        agg = self.engine.get_cohort_aggregation("stemi_01")
        self.assertEqual(agg["total_sessions"], 2)
        
        # Simulate deleting a session
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM session_metrics WHERE session_id = 'test_0'")
            conn.commit()
            
        # Verify dynamic aggregation is correct (no stale aggregates table)
        agg_after = self.engine.get_cohort_aggregation("stemi_01")
        self.assertEqual(agg_after["total_sessions"], 1)

    def test_large_scale_ingestion(self):
        import uuid
        start_time = time.time()
        
        # Mass ingest
        num_sessions = 10000
        for i in range(num_sessions):
            exp = copy.deepcopy(self.base_export)
            exp["session_data"]["session_id"] = str(uuid.uuid4())
            # Occasionally mix incomplete scenarios
            if i % 10 == 0:
                exp["session_data"]["current_node"] = "n1" 
            self.engine.try_ingest(exp)
            
        end_time = time.time()
        ingest_duration = end_time - start_time
        
        # Validate speed (10k simple UPSERTs should take < 5 seconds in SQLite with autocommit or similar)
        # Even with opening/closing connections every time, it should be reasonable.
        # But we won't strictly fail on speed in a CI environment, just print.
        print(f"\n[BENCHMARK] 10,000 Sessions Ingested in {ingest_duration:.2f} seconds.")
        print(f"[BENCHMARK] Avg Ingest Time: {(ingest_duration / num_sessions) * 1000:.2f} ms/session")
        
        # Query Speed
        q_start = time.time()
        agg = self.engine.get_cohort_aggregation("stemi_01")
        q_end = time.time()
        
        print(f"[BENCHMARK] Cohort Aggregation Query Latency: {(q_end - q_start) * 1000:.2f} ms")
        self.assertEqual(agg["total_sessions"], num_sessions)
        self.assertEqual(agg["completed_sessions"], 9000)

if __name__ == '__main__':
    unittest.main()
