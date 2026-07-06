from typing import Dict, Any

class ReportGenerator:
    """
    Consumes exported session data (audit_log and objective_assessments)
    to generate structured reports for various stakeholders.
    """
    
    @staticmethod
    def generate_trainee_report(export_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Generates a debrief report for the trainee based deterministically on the audit log.
        """
        session = export_data["session_data"]
        audit_log = session.get("audit_log", [])
        
        timeline = []
        strengths = []
        areas_for_improvement = []
        
        clinical_flags = {
            "identified_stemi": False,
            "selected_reperfusion": False,
            "optimal_antiplatelet": False,
            "rapid_ecg": False,
            "vf_arrest": False
        }
        
        for entry in audit_log:
            node_id = entry.get("node_id", "")
            if "debrief" in node_id.lower() or "end" in node_id.lower():
                continue
                
            node_title = entry.get("node_title", node_id)
            clinical_stage = node_id.replace("_", " ").title()
            selected_option = entry.get("selected_option_text", "")
            feedback = entry.get("feedback", "")
            scores = entry.get("score_deltas_applied", {})
            phys_effect = entry.get("physiology_effect", {})
            
            educational_statement = feedback
            for prefix in ["Correct. ", "Incorrect. ", "Incorrect and dangerous. ", "Incorrect and potentially fatal. ", "Incorrect priority. ", "Correct strategy. ", "Sub-optimal. ", "Correct strategy. However, "]:
                if educational_statement.startswith(prefix):
                    educational_statement = educational_statement[len(prefix):]
            if not educational_statement:
                educational_statement = selected_option
                
            total_delta = sum(scores.values())
            if total_delta > 0:
                correctness = "Correct"
                strengths.append(educational_statement)
                if node_id == "n1_initial_assessment" or node_id == "n2_ecg_acquisition_fast":
                    clinical_flags["rapid_ecg"] = True
                if "interpretation" in node_id:
                    clinical_flags["identified_stemi"] = True
                if "reperfusion" in node_id:
                    clinical_flags["selected_reperfusion"] = True
                if "treatment" in node_id and ("DAPT" in feedback or "antiplatelet" in feedback or "Aspirin" in selected_option):
                    clinical_flags["optimal_antiplatelet"] = True
            elif total_delta < 0:
                correctness = "Incorrect"
                areas_for_improvement.append(educational_statement)
                if node_id == "n6_vf_arrest":
                    clinical_flags["vf_arrest"] = True
            else:
                correctness = "Suboptimal"
                
            impact_strs = []
            for k, v in scores.items():
                if v != 0:
                    sign = "+" if v > 0 else ""
                    impact_strs.append(f"{sign}{v} {k.replace('_', ' ').title()}")
            score_impact = ", ".join(impact_strs) if impact_strs else "None"
            
            phys_impact_strs = []
            for k, v in phys_effect.items():
                phys_impact_strs.append(f"{k}: {v}")
            phys_impact = ", ".join(phys_impact_strs) if phys_impact_strs else "None"
            
            timeline.append({
                "node_title": node_title,
                "clinical_stage": clinical_stage,
                "selected_option": selected_option,
                "correctness": correctness,
                "score_impact": score_impact,
                "physiologic_impact": phys_impact
            })
            
        cumulative = session.get("cumulative_scores", {})
        
        max_points = {
            "diagnostic_accuracy": 20,
            "patient_safety": 10,
            "guideline_adherence": 30,
            "time_to_intervention": 20,
            "resource_utilization": 10,
            "communication": 10
        }
        
        domain_scores = {}
        for domain, score in cumulative.items():
            if score != 0:
                max_val = max_points.get(domain, max(score, 1))
                percentage = min(100, max(0, int((score / max_val) * 100)))
                domain_scores[domain] = {"score": percentage, "feedback": ""}
        
        overall_score = 0
        if domain_scores:
            overall_score = int(sum(d["score"] for d in domain_scores.values()) / len(domain_scores))
            
        initial_status = "Stable"
        if audit_log:
            first_phys = audit_log[0].get("physiology_state_before", {})
            if first_phys.get("hr", 0) == 0 and first_phys.get("sbp", 0) == 0:
                initial_status = "ARREST"
            elif first_phys.get("sbp", 0) < 90:
                initial_status = "UNSTABLE"
                
        final_phys = session.get("physiology_state", {})
        if final_phys.get("hr", 0) == 0 and final_phys.get("sbp", 0) == 0:
            final_outcome = "Cardiac Arrest"
        else:
            final_outcome = "Survived"
            
        complications = []
        for entry in audit_log:
            if "vf" in entry.get("node_id", "").lower():
                complications.append("Ventricular Fibrillation")
            if "shock" in entry.get("node_id", "").lower():
                complications.append("Cardiogenic Shock")
        
        patient_outcome = {
            "initial_status": initial_status,
            "course": "Dynamic progression based on interventions",
            "complications": ", ".join(set(complications)) or "None",
            "final_outcome": final_outcome
        }
        
        summary_parts = []
        if clinical_flags["rapid_ecg"] and clinical_flags["identified_stemi"]:
            summary_parts.append("The learner rapidly identified STEMI")
        elif clinical_flags["identified_stemi"]:
            summary_parts.append("The learner identified STEMI (though with some delay)")
        else:
            summary_parts.append("The learner failed to correctly identify STEMI")
            
        if clinical_flags["selected_reperfusion"]:
            summary_parts.append("selected appropriate reperfusion")
        else:
            summary_parts.append("did not select optimal reperfusion")
            
        if clinical_flags["optimal_antiplatelet"]:
            summary_parts.append("and administered optimal antiplatelet loading.")
        else:
            summary_parts.append("but omitted optimal antiplatelet loading.")
            
        if clinical_flags["vf_arrest"]:
            summary_parts.append("The case was complicated by Ventricular Fibrillation.")
            
        clinical_summary = ", ".join(summary_parts[:2]) + " " + summary_parts[2]
        if len(summary_parts) > 3:
            clinical_summary += " " + summary_parts[3]
            
        clinical_summary = clinical_summary[0].upper() + clinical_summary[1:]
        
        return {
            "overall_score": overall_score,
            "pass": overall_score >= 70,
            "final_diagnosis": "STEMI",
            "decision_timeline": timeline,
            "patient_outcome": patient_outcome,
            "scores": domain_scores,
            "strengths": list(set(strengths)) if strengths else ["No clear strengths identified."],
            "areas_for_improvement": list(set(areas_for_improvement)) if areas_for_improvement else ["No clear areas for improvement identified."],
            "case_summary": f"Clinical Summary: {clinical_summary}"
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
