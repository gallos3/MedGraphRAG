import os
import json
from flask import Blueprint, jsonify
from .analytics import AnalyticsEngine

dashboard_bp = Blueprint('dashboard_api', __name__, url_prefix='/api/dashboard')

APPROVED_DIR = os.path.join(os.path.dirname(__file__), "scenarios", "approved")

@dashboard_bp.route('/pathway-effectiveness', methods=['GET'])
def pathway_effectiveness():
    """
    Implements Join-at-Read pattern.
    1. Fetches analytics aggregates from SQLite (AnalyticsEngine).
    2. Fetches scenario metadata from Neo4j (Mocked here by reading approved/ folder).
    3. Merges them into an enriched view.
    """
    
    # 1. Fetch from Analytics Engine (SQLite)
    # The engine NEVER queries Neo4j.
    try:
        ae = AnalyticsEngine()
        cohorts = ae.get_all_cohorts()
    except Exception as e:
        return jsonify({"error": f"Analytics DB Error: {str(e)}"}), 500
        
    # 2. Fetch from Neo4j (Simulated via approved/ JSON files)
    # We only pull safe clinical metadata, no telemetry.
    neo4j_metadata = {}
    if os.path.exists(APPROVED_DIR):
        for filename in os.listdir(APPROVED_DIR):
            if filename.endswith(".json"):
                filepath = os.path.join(APPROVED_DIR, filename)
                try:
                    with open(filepath, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                        scenario_id = data.get("scenario_id", filename.replace(".json", ""))
                        neo4j_metadata[scenario_id] = {
                            "title": data.get("title", "Untitled"),
                            "competencies": data.get("educational_framework", {}).get("competency_mapping", [])
                        }
                except Exception:
                    pass
                    
    # 3. Join-at-Read
    enriched_results = []
    for cohort in cohorts:
        scenario_id = cohort["scenario_id"]
        meta = neo4j_metadata.get(scenario_id, {"title": "Unknown (Not in Graph)", "competencies": []})
        
        enriched_results.append({
            "scenario_id": scenario_id,
            "scenario_version": cohort["scenario_version"],
            "title": meta["title"],
            "competencies": meta["competencies"],
            "metrics": {
                "total_sessions": cohort["total_sessions"],
                "completion_rate": cohort["completion_rate"],
                "avg_diagnostic_accuracy": cohort["avg_diagnostic_accuracy"],
                "avg_patient_safety": cohort["avg_patient_safety"]
            }
        })
        
    return jsonify({"cohorts": enriched_results})

@dashboard_bp.route('/learner/<pseudonymous_id>', methods=['GET'])
def learner_progression(pseudonymous_id):
    """
    Implements Join-at-Read pattern for longitudinal competency tracking.
    1. Fetches learner history from SQLite.
    2. Fetches competency mappings from Neo4j.
    3. Calculates competency mastery across time.
    """
    try:
        ae = AnalyticsEngine()
        history = ae.get_learner_progression(pseudonymous_id)
    except Exception as e:
        return jsonify({"error": f"Analytics DB Error: {str(e)}"}), 500
        
    if not history:
        return jsonify({"pseudonymous_id": pseudonymous_id, "history": [], "competencies": {}})

    # Fetch Neo4j metadata (Mocked via approved directory)
    neo4j_metadata = {}
    if os.path.exists(APPROVED_DIR):
        for filename in os.listdir(APPROVED_DIR):
            if filename.endswith(".json"):
                filepath = os.path.join(APPROVED_DIR, filename)
                try:
                    with open(filepath, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                        s_id = data.get("scenario_id", filename.replace(".json", ""))
                        neo4j_metadata[s_id] = data.get("educational_framework", {}).get("competency_mapping", [])
                except Exception:
                    pass
                    
    # Join-at-Read: Aggregate Competencies
    competency_scores = {}
    enriched_history = []
    
    for session in history:
        s_id = session["scenario_id"]
        competencies = neo4j_metadata.get(s_id, [])
        
        # We'll use diagnostic_accuracy as the primary score for mastery
        score = session["diagnostic_accuracy"] or 0.0
        
        for comp in competencies:
            if comp not in competency_scores:
                competency_scores[comp] = {"total_score": 0.0, "attempts": 0}
            competency_scores[comp]["total_score"] += score
            competency_scores[comp]["attempts"] += 1
            
        enriched_history.append({
            "session_id": session["session_id"],
            "scenario_id": s_id,
            "scenario_version": session["scenario_version"],
            "scenario_hash": session["scenario_hash"],
            "competencies": competencies,
            "diagnostic_accuracy": score,
            "patient_safety": session["patient_safety"],
            "created_at": session["created_at"]
        })
        
    mastery = {}
    for comp, stats in competency_scores.items():
        mastery[comp] = round(stats["total_score"] / stats["attempts"], 2)
        
    return jsonify({
        "pseudonymous_id": pseudonymous_id,
        "history": enriched_history,
        "competency_mastery": mastery
    })
