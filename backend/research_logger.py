import csv
import os
from datetime import datetime
from config import REPORTS_FOLDER

CSV_FILE = os.path.join(REPORTS_FOLDER, "research_evaluations.csv")

def log_osce_evaluation(osce_data: dict, history: list, student_name: str = "Anonymous"):
    """
    Appends an OSCE evaluation result and transcript to the research database.
    Transcripts are saved locally for blinded human rating (de-identified).
    Note: Cases are AI-generated, so no real patient PHI exists.
    """
    file_exists = os.path.isfile(CSV_FILE)
    
    # Define columns
    fieldnames = [
        "timestamp", "case_id", "student_name", "scenario_type", "model_version", "guideline_version", "rubric_version", "seed",
        "case_summary", "final_diagnosis", "student_diagnosis", "overall_score", "pass",
        "score_history", "score_physical", "score_diagnosis", "score_management", "score_pharmacology",
        "num_turns", "critical_errors_count", "critical_errors_list",
        "web_toggle", "retrieved_passages_count",
        "expert_overall_score", "expert_comments", "agreement_notes"
    ]

    # Flatten the nested scores from the JSON
    scores = osce_data.get("scores", {})
    case_id = osce_data.get("case_id", datetime.now().strftime("%Y%m%d_%H%M%S"))
    seed = osce_data.get("seed", 42)
    model_version = osce_data.get("model_version", "Qwen2.5-3B-Q4")
    guideline_version = osce_data.get("guideline_version", "ESC-2023/2024")
    
    # Read deterministic critical errors
    critical_errors_list = osce_data.get("critical_errors_list", [])
    
    citations = osce_data.get("citations", [])
    
    # --- SAVE FULL TRANSCRIPT FOR BLIND REVIEW ---
    transcript_folder = os.path.join(REPORTS_FOLDER, "transcripts")
    os.makedirs(transcript_folder, exist_ok=True)
    transcript_path = os.path.join(transcript_folder, f"transcript_{case_id}.txt")
    
    try:
        with open(transcript_path, "w", encoding="utf-8") as tf:
            tf.write(f"CASE ID: {case_id}\n")
            tf.write(f"STUDENT: {student_name}\n")
            tf.write(f"SEED: {seed}\n")
            tf.write(f"MODEL: {model_version}\n")
            tf.write("-" * 40 + "\n")
            for idx, msg in enumerate(history):
                role = "STUDENT" if msg.get('role') == 'user' else "PROFESSOR"
                tf.write(f"[Turn {idx+1}] {role}: {msg.get('text', '')}\n\n")
    except Exception as e:
        print(f"[RESEARCH ERROR] Could not save transcript: {e}")

    try:
        with open(CSV_FILE, mode='a', newline='', encoding='utf-8-sig') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            
            if not file_exists:
                writer.writeheader()

            writer.writerow({
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "case_id": case_id,
                "student_name": student_name,
                "scenario_type": osce_data.get("scenario_type", "Unknown"),
                "model_version": model_version,
                "guideline_version": guideline_version,
                "rubric_version": "v1.0",
                "seed": seed,
                "case_summary": osce_data.get("case_summary", ""),
                "final_diagnosis": osce_data.get("final_diagnosis", ""),
                "student_diagnosis": osce_data.get("student_diagnosis", ""),
                "overall_score": osce_data.get("overall_score", 0),
                "pass": osce_data.get("pass", False),
                # Sub-scores
                "score_history": scores.get("history_taking", {}).get("score", 0),
                "score_physical": scores.get("physical_examination", {}).get("score", 0),
                "score_diagnosis": scores.get("diagnosis", {}).get("score", 0),
                "score_management": scores.get("management", {}).get("score", 0),
                "score_pharmacology": scores.get("pharmacology", {}).get("score", 0),
                
                "num_turns": len(history),
                "critical_errors_count": len(critical_errors_list),
                "critical_errors_list": ";".join(critical_errors_list),
                "web_toggle": osce_data.get("web_toggle", False),
                "retrieved_passages_count": len(citations),
                
                # Reference to the transcript file
                "agreement_notes": f"Transcript: transcript_{case_id}.txt",
                # Empty fields for the Cardiologist to fill
                "expert_overall_score": "",
                "expert_comments": ""
            })
        print(f"[RESEARCH] Evaluation logged. Case ID: {case_id}")

    except Exception as e:
        print(f"[RESEARCH ERROR] Could not log evaluation: {e}")
