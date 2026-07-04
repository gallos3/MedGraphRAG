from typing import Dict, Any

class ReportGenerator:
    """
    Consumes exported session data (audit_log and objective_assessments)
    to generate structured reports for various stakeholders.
    """
    
    @staticmethod
    def generate_trainee_report(export_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Generates a debrief report for the trainee, summarizing their choices,
        scores, and achieved learning objectives.
        """
        session = export_data["session_data"]
        return {
            "report_type": "Trainee Report",
            "scenario_id": session["scenario_id"],
            "final_scores": session["cumulative_scores"],
            "achieved_objectives": session["achieved_objectives"],
            "total_steps_taken": len(session["audit_log"]),
            "feedback": "Detailed node-by-node feedback will be synthesized here."
        }

    @staticmethod
    def generate_educator_report(export_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Generates a comprehensive report for the clinical educator, including
        competency mappings and evidence pathways utilized by the trainee.
        """
        session = export_data["session_data"]
        meta = export_data["export_metadata"]
        return {
            "report_type": "Educator Competency Report",
            "scenario_versions": meta["scenario_versions"],
            "competency_mapping": meta["competency_mapping"],
            "final_scores": session["cumulative_scores"],
            "evidence_pathways_utilized": session["approved_evidence_used"],
            "critical_errors_flagged": [] # Placeholder for future critical error parsing
        }

    @staticmethod
    def export_research_dataset(export_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Generates a rigid, anonymized dataset for research analysis, focusing
        strictly on the deterministic audit log and exact physiology states.
        """
        session = export_data["session_data"]
        # Strip potentially identifying or narrative text, keep only pure data
        anonymized_audit = []
        for entry in session["audit_log"]:
            anonymized_audit.append({
                "timestamp": entry["timestamp"],
                "node_id": entry["node_id"],
                "selected_option": entry["selected_option"],
                "physiology_state_after": entry["physiology_state_after"],
                "score_deltas": entry["score_deltas_applied"]
            })
            
        return {
            "dataset_type": "Research Export",
            "scenario_id": session["scenario_id"],
            "audit_trail": anonymized_audit
        }
