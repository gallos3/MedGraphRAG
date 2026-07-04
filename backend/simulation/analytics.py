import sqlite3
import os
import json
import time
import logging
from typing import Dict, Any, List

logger = logging.getLogger(__name__)

class AnalyticsEngine:
    """
    Isolated Analytics Foundation for MEDGraphRAG.
    Strictly consumes quantitative metrics. NEVER stores ground_truth or narrative data.
    """
    def __init__(self, db_path: str = None):
        if db_path is None:
            db_dir = os.path.join(os.path.dirname(__file__), "data")
            os.makedirs(db_dir, exist_ok=True)
            self.db_path = os.path.join(db_dir, "analytics.db")
        else:
            self.db_path = db_path
            
        self._init_db()

    def _init_db(self):
        """Initializes the strictly quantitative SQLite schema."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # Versioning
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS analytics_metadata (
                    schema_version TEXT PRIMARY KEY,
                    created_at INTEGER,
                    last_migration INTEGER
                )
            """)
            
            # Insert version if empty
            cursor.execute("SELECT schema_version FROM analytics_metadata LIMIT 1")
            if not cursor.fetchone():
                cursor.execute("""
                    INSERT INTO analytics_metadata (schema_version, created_at, last_migration)
                    VALUES ('1.0', ?, ?)
                """, (int(time.time()), int(time.time())))
            
            # Session Metrics
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS session_metrics (
                    session_id TEXT PRIMARY KEY,
                    scenario_id TEXT NOT NULL,
                    pseudonymous_id TEXT DEFAULT 'anonymous',
                    scenario_version INTEGER DEFAULT 1,
                    scenario_hash TEXT DEFAULT 'legacy',
                    diagnostic_accuracy REAL,
                    patient_safety REAL,
                    time_to_intervention REAL,
                    duration_seconds INTEGER,
                    completed INTEGER,
                    step_count INTEGER,
                    created_at INTEGER
                )
            """)
            
            # Migration: Add scenario_version to existing tables
            cursor.execute("PRAGMA table_info(session_metrics)")
            columns = [col[1] for col in cursor.fetchall()]
            if "scenario_version" not in columns:
                cursor.execute("ALTER TABLE session_metrics ADD COLUMN scenario_version INTEGER DEFAULT 1")
            if "scenario_hash" not in columns:
                cursor.execute("ALTER TABLE session_metrics ADD COLUMN scenario_hash TEXT DEFAULT 'legacy'")
            if "pseudonymous_id" not in columns:
                cursor.execute("ALTER TABLE session_metrics ADD COLUMN pseudonymous_id TEXT DEFAULT 'anonymous'")
            
            conn.commit()
            # Indexes
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_session_scenario ON session_metrics(scenario_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_session_created ON session_metrics(created_at)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_pseudonymous ON session_metrics(pseudonymous_id, created_at)")
            
            conn.commit()

    def ingest_session_file(self, filepath: str) -> bool:
        """
        Safely consumes a saved JSON file. 
        Idempotent UPSERT prevents duplicate counting.
        """
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except Exception as e:
            logger.error(f"Analytics ingestion failed reading file {filepath}: {e}")
            return False
            
        return self.try_ingest(data)

    def try_ingest(self, export_data: Dict[str, Any]) -> bool:
        """
        The core ingestion logic. Explicitly allowlists exact scalar fields.
        No arrays, narrative text, or nested objects enter the DB.
        """
        try:
            session = export_data.get("session_data", {})
            meta = export_data.get("export_metadata", {})
            
            session_id = session.get("session_id")
            scenario_id = session.get("scenario_id")
            pseudonymous_id = session.get("pseudonymous_id", "anonymous")
            scenario_version = session.get("scenario_version", 1)
            scenario_hash = session.get("scenario_hash", "legacy")
            
            if not session_id or not scenario_id:
                return False
                
            scores = session.get("cumulative_scores", {})
            diag_acc = float(scores.get("diagnostic_accuracy", 0.0))
            pat_safe = float(scores.get("patient_safety", 0.0))
            time_int = float(scores.get("time_to_intervention", 0.0))
            
            audit_log = session.get("audit_log", [])
            step_count = len(audit_log)
            
            duration_seconds = 0
            if step_count >= 2:
                try:
                    duration_seconds = int(audit_log[-1]["timestamp"] - audit_log[0]["timestamp"])
                except Exception:
                    pass
                    
            completed = 1 if session.get("current_node") == "END" else 0
            created_at = int(meta.get("exported_at", time.time()))

            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    INSERT INTO session_metrics (
                        session_id, scenario_id, pseudonymous_id, scenario_version, scenario_hash, diagnostic_accuracy, patient_safety,
                        time_to_intervention, duration_seconds, completed, step_count, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(session_id) DO UPDATE SET
                        pseudonymous_id=excluded.pseudonymous_id,
                        scenario_version=excluded.scenario_version,
                        scenario_hash=excluded.scenario_hash,
                        diagnostic_accuracy=excluded.diagnostic_accuracy,
                        patient_safety=excluded.patient_safety,
                        time_to_intervention=excluded.time_to_intervention,
                        duration_seconds=excluded.duration_seconds,
                        completed=excluded.completed,
                        step_count=excluded.step_count
                """, (
                    session_id, scenario_id, pseudonymous_id, scenario_version, scenario_hash, diag_acc, pat_safe, 
                    time_int, duration_seconds, completed, step_count, created_at
                ))
                conn.commit()
            return True
            
        except Exception as e:
            logger.error(f"Analytics insertion failed: {e}")
            return False

    def get_cohort_aggregation(self, scenario_id: str, scenario_version: int = None) -> Dict[str, Any]:
        """
        Computes dynamic cohort aggregates securely using SQL GROUP BY.
        No persistent aggregates table is used to prevent stale data.
        """
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            if scenario_version is not None:
                cursor.execute("""
                    SELECT 
                        COUNT(session_id),
                        AVG(diagnostic_accuracy),
                        AVG(patient_safety),
                        AVG(duration_seconds),
                        SUM(completed)
                    FROM session_metrics
                    WHERE scenario_id = ? AND scenario_version = ?
                """, (scenario_id, scenario_version))
            else:
                cursor.execute("""
                    SELECT 
                        COUNT(session_id),
                        AVG(diagnostic_accuracy),
                        AVG(patient_safety),
                        AVG(duration_seconds),
                        SUM(completed)
                    FROM session_metrics
                    WHERE scenario_id = ?
                """, (scenario_id,))
            
            row = cursor.fetchone()
            
            count = row[0] or 0
            if count == 0:
                return {"total_sessions": 0}
                
            return {
                "scenario_id": scenario_id,
                "scenario_version": scenario_version,
                "total_sessions": count,
                "completed_sessions": row[4] or 0,
                "avg_diagnostic_accuracy": round(row[1], 2) if row[1] else 0.0,
                "avg_patient_safety": round(row[2], 2) if row[2] else 0.0,
                "avg_duration_seconds": round(row[3], 2) if row[3] else 0.0,
                "completion_rate": round(((row[4] or 0) / count) * 100, 2)
            }

    def get_all_cohorts(self) -> List[Dict[str, Any]]:
        """
        Fetches all cohort aggregations grouped by scenario_id and scenario_version.
        This provides the global analytics.
        """
        cohorts = []
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT 
                    scenario_id,
                    scenario_version,
                    COUNT(session_id),
                    AVG(diagnostic_accuracy),
                    AVG(patient_safety),
                    AVG(duration_seconds),
                    SUM(completed)
                FROM session_metrics
                GROUP BY scenario_id, scenario_version
            """)
            
            for row in cursor.fetchall():
                count = row[2] or 0
                cohorts.append({
                    "scenario_id": row[0],
                    "scenario_version": row[1],
                    "total_sessions": count,
                    "completed_sessions": row[6] or 0,
                    "avg_diagnostic_accuracy": round(row[3], 2) if row[3] else 0.0,
                    "avg_patient_safety": round(row[4], 2) if row[4] else 0.0,
                    "avg_duration_seconds": round(row[5], 2) if row[5] else 0.0,
                    "completion_rate": round(((row[6] or 0) / count) * 100, 2) if count > 0 else 0.0
                })
        return cohorts

    def get_learner_progression(self, pseudonymous_id: str) -> List[Dict[str, Any]]:
        """
        Fetches all historical session metrics for a specific pseudonymous learner,
        ordered by creation time, safely enabling longitudinal academic tracking.
        """
        history = []
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT 
                    session_id,
                    scenario_id,
                    scenario_version,
                    scenario_hash,
                    diagnostic_accuracy,
                    patient_safety,
                    duration_seconds,
                    completed,
                    created_at
                FROM session_metrics
                WHERE pseudonymous_id = ?
                ORDER BY created_at ASC
            """, (pseudonymous_id,))
            
            for row in cursor.fetchall():
                history.append({
                    "session_id": row[0],
                    "scenario_id": row[1],
                    "scenario_version": row[2],
                    "scenario_hash": row[3],
                    "diagnostic_accuracy": row[4],
                    "patient_safety": row[5],
                    "duration_seconds": row[6],
                    "completed": bool(row[7]),
                    "created_at": row[8]
                })
        return history
