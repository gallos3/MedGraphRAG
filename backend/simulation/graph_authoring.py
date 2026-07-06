import json
import time
import os
import uuid
from typing import Dict, Any, List
from .graph_validator import validate_scenario_graph

class EvidenceExtractor:
    def __init__(self, llm_callable=None, rag_callable=None):
        self.llm_callable = llm_callable
        self.rag_callable = rag_callable

    def extract(self, topic_seed: str) -> List[Dict[str, Any]]:
        # In a real environment, this queries the RAG/Neo4j databases
        # For now, we mock the extraction based on the seed
        return [
            {"passage_id": "esc_acs_2023_01", "source_type": "ESC", "text": f"Primary guideline for {topic_seed} management."},
            {"passage_id": "pubmed_trial_456", "source_type": "PubMed", "text": f"Recent controversial trial regarding {topic_seed}."}
        ]


class EvidenceRanker:
    def __init__(self, llm_callable=None):
        self.llm_callable = llm_callable

    def rank_evidence(self, raw_evidence: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Ranks evidence and generates the Evidence Report Artifact.
        """
        primary = []
        secondary = []
        conflicting = []
        
        # Mock logic based on source_type
        for ev in raw_evidence:
            if ev.get("source_type") in ["ESC", "ACC_AHA"]:
                primary.append({
                    "source_type": ev.get("source_type"),
                    "passage_id": ev.get("passage_id"),
                    "rank": 1,
                    "rationale": "High-authority clinical guideline."
                })
            elif ev.get("source_type") == "PubMed":
                conflicting.append({
                    "source_type": ev.get("source_type"),
                    "passage_id": ev.get("passage_id"),
                    "rank": 3,
                    "rationale": "Single trial, potentially conflicting with guidelines."
                })
            else:
                secondary.append({
                    "source_type": ev.get("source_type"),
                    "passage_id": ev.get("passage_id"),
                    "rank": 2,
                    "rationale": "Supporting evidence."
                })
                
        return {
            "evidence_report_id": str(uuid.uuid4()),
            "timestamp": time.time(),
            "ranked_evidence": {
                "primary": primary,
                "secondary": secondary,
                "conflicting": conflicting
            }
        }


class StructuredClinicalTruthBuilder:
    def __init__(self, llm_callable=None):
        self.llm_callable = llm_callable

    def build_truth(self, topic_seed: str, evidence_report: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "ground_truth": {
                "true_diagnosis": f"Acute {topic_seed}",
                "disease_severity": "High risk",
                "culprit_lesion": "Primary vessel",
                "hidden_findings": "Complications expected if delayed."
            },
            "educational_framework": {
                "learning_objectives": [f"Identify {topic_seed} rapidly", "Apply guideline therapy"],
                "competency_mapping": {"ACGME": ["Medical Knowledge", "Patient Care"]}
            }
        }


class NodeAndOptionGenerator:
    def __init__(self, llm_callable=None):
        self.llm_callable = llm_callable

    def generate_scenario_body(self, truth_payload: Dict[str, Any], evidence_report: Dict[str, Any]) -> Dict[str, Any]:
        # Mock graph generation
        return {
            "start_node": "n1",
            "nodes": {
                "n1": {
                    "clinical_state": {
                        "physiology_triggers": {"disease_progression": "stemi_onset", "time_elapsed_mins": 0},
                        "patient_status": "Patient is in distress."
                    },
                    "question": "What is the next step?",
                    "options": {
                        "A": {
                            "text": "Administer guideline therapy",
                            "next_node": "END",
                            "physiology_effects": {"treatment": "aspirin_300mg"},
                            "feedback": "Correct application of guidelines.",
                            "scoring": {
                                "diagnostic_accuracy": 10, "patient_safety": 10,
                                "guideline_adherence": 10, "resource_utilization": 10,
                                "time_to_intervention": 10, "communication": 10
                            },
                            "objective_assessment": {"LO1": "Achieved"},
                            "evidence_pathways": {
                                "ESC_Pathway": {
                                    "source_type": "ESC", "guideline": "ESC 2023",
                                    "passage_id": evidence_report["ranked_evidence"]["primary"][0]["passage_id"],
                                    "evidence_level": "Class I", "approval_status": "draft",
                                    "rationale": "Generated mapped pathway."
                                }
                            }
                        }
                    }
                }
            }
        }


class AuthoringStylist:
    def __init__(self, llm_callable=None):
        self.llm_callable = llm_callable

    def generate_vignettes(self, body: Dict[str, Any], patient_profile: Dict[str, Any] = None) -> Dict[str, Any]:
        """
        Generates the approved_vignette text for each node based on the abstract clinical state,
        using an LLM to flesh out demographics and history upfront.
        """
        if not patient_profile:
            patient_profile = {
                "demographics": {"age": 60, "sex": "unknown"},
                "medical_history": [],
                "risk_factors": [],
                "family_history": []
            }
        
        enhanced_body = dict(body)
        enhanced_body["patient_profile"] = patient_profile

        for node_id, node_data in enhanced_body.get("nodes", {}).items():
            state = node_data.get("clinical_state", {})
            # Mocking the LLM call for authoring time
            state["approved_vignette"] = f"A {patient_profile['demographics']['age']}-year-old {patient_profile['demographics']['sex']} presents. " + state.get("patient_status", "")
            node_data["clinical_state"] = state
            
        return enhanced_body


class AdversarialMedicalReviewer:
    def __init__(self, llm_callable=None):
        self.llm_callable = llm_callable

    def review(self, draft_scenario: Dict[str, Any]) -> bool:
        """
        Independent LLM agent that attempts to find clinical contradictions or hallucinated citations.
        Returns True if PASS, raises ValueError if FAIL.
        """
        # In reality, this passes the JSON to an LLM with a strict adversarial prompt.
        # Here we mock a successful review.
        return True


class GraphCompiler:
    @staticmethod
    def assemble_and_validate(topic_seed: str, truth: Dict, body: Dict, evidence_report: Dict) -> Dict[str, Any]:
        stylist = AuthoringStylist()
        enhanced_body = stylist.generate_vignettes(body)
        
        scenario = {
            "scenario_id": f"scenario_{int(time.time())}",
            "versions": {"scenario_version": "1.0.0", "guideline_version": "2024", "review_version": "0.0.1"},
            "title": f"{topic_seed} Case",
            "governance": {
                "validation_status": "draft",
                "clinical_review": {"reviewer": "Pending", "status": "pending", "timestamp": ""},
                "evidence_review": {"reviewer": "Pending", "status": "pending", "timestamp": ""},
                "approval_history": [{"status": "draft", "timestamp": time.time(), "actor": "Authoring Pipeline"}]
            }
        }
        scenario.update(truth)
        scenario.update(enhanced_body)
        
        # Validate against our strict schema
        val_result = validate_scenario_graph(scenario)
        if not val_result["valid"]:
            raise ValueError(f"Schema Validation Failed: {val_result['errors']}")
            
        return scenario


class AuthoringPipeline:
    def __init__(self):
        self.extractor = EvidenceExtractor()
        self.ranker = EvidenceRanker()
        self.truth_builder = StructuredClinicalTruthBuilder()
        self.generator = NodeAndOptionGenerator()
        self.adversary = AdversarialMedicalReviewer()
        self.compiler = GraphCompiler()
        
        self.draft_dir = os.path.join(os.path.dirname(__file__), "scenarios", "draft")
        self.reports_dir = os.path.join(os.path.dirname(__file__), "scenarios", "evidence_reports")
        os.makedirs(self.draft_dir, exist_ok=True)
        os.makedirs(self.reports_dir, exist_ok=True)

    def run(self, topic_seed: str) -> str:
        """
        Executes the full pipeline and returns the saved scenario filepath.
        """
        print("[PIPELINE] Stage 1: Extracting evidence...")
        raw_evidence = self.extractor.extract(topic_seed)
        
        print("[PIPELINE] Stage 2: Ranking evidence & creating report...")
        evidence_report = self.ranker.rank_evidence(raw_evidence)
        
        print("[PIPELINE] Stage 3: Building Structured Clinical Truth...")
        truth_payload = self.truth_builder.build_truth(topic_seed, evidence_report)
        
        print("[PIPELINE] Stage 4: Generating nodes & options...")
        body_payload = self.generator.generate_scenario_body(truth_payload, evidence_report)
        
        # Combine manually for adversarial review
        temp_scenario = {**truth_payload, **body_payload}
        
        print("[PIPELINE] Stage 5: Adversarial Review...")
        self.adversary.review(temp_scenario)
        
        print("[PIPELINE] Stage 6: Compiling and Validating...")
        final_scenario = self.compiler.assemble_and_validate(topic_seed, truth_payload, body_payload, evidence_report)
        
        # Save output
        scenario_file = os.path.join(self.draft_dir, f"{final_scenario['scenario_id']}.json")
        report_file = os.path.join(self.reports_dir, f"{final_scenario['scenario_id']}_evidence.json")
        
        with open(scenario_file, 'w', encoding='utf-8') as f:
            json.dump(final_scenario, f, indent=2)
            
        with open(report_file, 'w', encoding='utf-8') as f:
            json.dump(evidence_report, f, indent=2)
            
        print(f"[PIPELINE] Success! Draft scenario saved to {scenario_file}")
        return scenario_file
