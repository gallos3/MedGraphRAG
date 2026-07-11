import json
import logging
from typing import Dict, Any, Optional, List
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from database import execute_cypher
from medical_rag import search_medical_corpus

logger = logging.getLogger(__name__)

class ConstraintAssembler:
    """
    Assembles a structured JSON constraint package from Neo4j and FAISS.
    Acts as the strict context boundary for AI scenario generation.
    """
    
    def __init__(self, disease_name: str, competency_id: Optional[str] = None, difficulty: Optional[str] = None):
        self.disease_name = disease_name
        self.competency_id = competency_id
        self.difficulty = difficulty

    def _get_disease_context(self) -> Dict[str, Any]:
        """Fetches core clinical relationships from Neo4j."""
        query = """
            MATCH (d:Disease {name: $disease})
            OPTIONAL MATCH (d)-[rs:PRESENTS_WITH]->(s:Symptom)
            OPTIONAL MATCH (d)-[rt:TREATED_BY]->(dr:Drug)
            OPTIONAL MATCH (d)-[rd:DIAGNOSED_BY]->(e:Exam)
            RETURN d,
                   collect(DISTINCT {name: s.name, type: type(rs)}) as symptoms,
                   collect(DISTINCT {name: dr.name, type: type(rt), class: rt.class}) as treatments,
                   collect(DISTINCT {name: e.name, type: type(rd)}) as exams
        """
        results = execute_cypher(query, {"disease": self.disease_name}, format_output=False)
        
        if not results or not results[0].get("d"):
            return {"name": self.disease_name, "error": "Disease not found in knowledge graph"}
            
        record = results[0]
        disease_node = record["d"]
        
        return {
            "name": disease_node.get("name", self.disease_name),
            "symptoms": [s for s in record["symptoms"] if s.get("name")],
            "treatments": [t for t in record["treatments"] if t.get("name")],
            "exams": [e for e in record["exams"] if e.get("name")]
        }

    def _get_differential_diagnoses(self) -> List[Dict[str, Any]]:
        """Finds diseases sharing common symptoms (CO_OCCURS_WITH or PRESENTS_WITH intersection)."""
        query = """
            MATCH (d:Disease {name: $disease})-[:PRESENTS_WITH]->(s:Symptom)
            MATCH (other:Disease)-[:PRESENTS_WITH]->(s)
            WHERE d <> other
            RETURN other.name as differential, collect(s.name) as shared_symptoms
            ORDER BY size(shared_symptoms) DESC
            LIMIT 5
        """
        results = execute_cypher(query, {"disease": self.disease_name}, format_output=False)
        if isinstance(results, str): # Handle error string fallback
            return []
            
        return [{"name": r["differential"], "shared_symptoms": r["shared_symptoms"]} for r in results]

    def _get_guidelines(self) -> Dict[str, Any]:
        """Fetches related guidelines from graph and retrieves text via RAG."""
        graph_query = """
            MATCH (d:Disease {name: $disease})-[:TREATED_BY]->(dr:Drug)<-[:RECOMMENDS]-(g:Guideline)
            RETURN DISTINCT g.title as title, g.source as source
        """
        graph_results = execute_cypher(graph_query, {"disease": self.disease_name}, format_output=False)
        if isinstance(graph_results, str):
            graph_results = []
            
        # We use max_chars=0 to return full passages instead of truncated snippets
        rag_passages = search_medical_corpus(f"{self.disease_name} management and guidelines", k=3, max_chars=0)
        
        return {
            "graph_guidelines": graph_results,
            "rag_excerpts": rag_passages
        }

    def _get_pedagogy(self) -> Dict[str, Any]:
        """Retrieves competencies and learning objectives."""
        pedagogy = {}
        if self.competency_id:
            query = """
                MATCH (c:Competency {competency_id: $comp_id})
                OPTIONAL MATCH (c)-[:DECOMPOSED_INTO]->(lo:LearningObjective)
                RETURN c, collect(DISTINCT lo) as objectives
            """
            results = execute_cypher(query, {"comp_id": self.competency_id}, format_output=False)
            if results and not isinstance(results, str):
                record = results[0]
                comp = record["c"]
                if comp:
                    pedagogy["competency"] = dict(comp)
                    pedagogy["learning_objectives"] = [dict(lo) for lo in record["objectives"] if lo]
        return pedagogy

    def _get_evidence_assets(self) -> List[Dict[str, Any]]:
        """Retrieves evidence assets linked to this disease and related pedagogy."""
        query = """
            MATCH (a:EvidenceAsset)-[:DEPICTS]->(d:Disease {name: $disease})
            OPTIONAL MATCH (lo:LearningObjective)-[:ASSESSED_BY]->(a)
            RETURN a.asset_id as asset_id, 
                   a.type as type, 
                   a.description as description,
                   collect(lo.objective_id) as linked_objectives
        """
        results = execute_cypher(query, {"disease": self.disease_name}, format_output=False)
        if isinstance(results, str):
            return []
            
        assets = []
        for r in results:
            if not r["asset_id"]:
                continue
            assets.append({
                "id": r["asset_id"],
                "type": r["type"],
                "description": r["description"],
                "educational_purpose": f"To assess identification of {r['type']} related to {self.disease_name}",
                "linked_objectives": [lo for lo in r["linked_objectives"] if lo]
            })
        return assets

    def _get_prior_scenarios(self) -> List[Dict[str, Any]]:
        """Retrieves prior published scenarios that teach this disease."""
        query = """
            MATCH (s:Scenario {status: 'published'})-[:TARGETS_DISEASE]->(d:Disease {name: $disease})
            RETURN s.scenario_id as id, s.title as title, s.difficulty as difficulty
        """
        results = execute_cypher(query, {"disease": self.disease_name}, format_output=False)
        if isinstance(results, str):
            return []
        return [{"id": r["id"], "title": r["title"], "difficulty": r["difficulty"]} for r in results if r["id"]]

    def _get_scenario_patterns(self) -> List[Dict[str, Any]]:
        """Retrieves a collection of recommended structural patterns."""
        # Simple retrieval of patterns. Could be filtered by difficulty or disease complexity.
        query = """
            MATCH (p:ScenarioPattern)
            RETURN p.pattern_id as id, p.name as name, p.motif_type as motif_type, p.complexity as complexity
            LIMIT 3
        """
        results = execute_cypher(query, {}, format_output=False)
        if isinstance(results, str):
            return []
        return [{"id": r["id"], "name": r["name"], "motif_type": r["motif_type"], "complexity": r["complexity"]} for r in results if r["id"]]

    def _get_generation_constraints(self) -> Dict[str, Any]:
        """Provides static meta-constraints to instruct the generation layer."""
        return {
            "strict_adherence": True,
            "hallucination_prevention": "Do not introduce diseases, drugs, or exams that are not present in the 'disease' or 'differential_diagnoses' contexts.",
            "target_difficulty": self.difficulty or "intermediate",
            "narrative_tone": "Clinical, objective, and professional",
            "branching_rules": "Incorrect decision paths must lead to clinically realistic adverse outcomes backed by the pathophysiology of the target disease."
        }

    def assemble(self) -> Dict[str, Any]:
        """Executes the pipeline and returns the full JSON constraint package."""
        
        disease_ctx = self._get_disease_context()
        disease_ctx["differential_diagnoses"] = self._get_differential_diagnoses()
        
        return {
            "target": {
                "disease": self.disease_name,
                "competency_id": self.competency_id,
                "difficulty": self.difficulty
            },
            "disease_context": disease_ctx,
            "guideline_context": self._get_guidelines(),
            "pedagogy_context": self._get_pedagogy(),
            "evidence_assets": self._get_evidence_assets(),
            "prior_scenarios": self._get_prior_scenarios(),
            "scenario_patterns": self._get_scenario_patterns(),
            "generation_constraints": self._get_generation_constraints()
        }
