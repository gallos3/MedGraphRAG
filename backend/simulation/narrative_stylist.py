from typing import Dict, Any, List
import json

class FactContractValidationError(Exception):
    """Exception raised when a Fact Contract violates strict isolation rules."""
    pass

class FactContractValidator:
    ALLOWED_KEYS = {
        "context",
        "patient_vitals_snapshot",
        "approved_clinical_facts",
        "approved_evidence_context",
        "pending_question",
        "available_options"
    }

    FORBIDDEN_KEYS = {
        "ground_truth",
        "next_node",
        "scoring",
        "governance",
        "approval_history",
        "physiology_effects",
        "evidence_pathways",
        "hidden_findings"
    }

    @classmethod
    def validate(cls, payload: Dict[str, Any]) -> bool:
        # 1. Check for any explicitly forbidden keys
        for key in cls.FORBIDDEN_KEYS:
            if key in payload:
                raise FactContractValidationError(f"CRITICAL LEAK: Forbidden key '{key}' found in Fact Contract.")
            
            # Also do a deep string search just in case nested objects leaked it
            payload_str = json.dumps(payload)
            if f'"{key}"' in payload_str:
                raise FactContractValidationError(f"CRITICAL LEAK: Forbidden key '{key}' detected in nested structure.")

        # 2. Check that ONLY allowed keys are present at the root
        for key in payload.keys():
            if key not in cls.ALLOWED_KEYS:
                raise FactContractValidationError(f"SCHEMA VIOLATION: Unrecognized key '{key}' found in Fact Contract.")

        return True


class NarrativeStylist:
    """
    Pure presentation layer. Transforms a rigid Fact Contract into an LLM prompt.
    Does not evaluate logic, compute scores, or access unapproved pathways.
    """
    
    SYSTEM_PROMPT = (
        "You are the Narrative Stylist for a medical simulation. Your singular job is to transform the provided JSON `Fact Contract` into an immersive, natural-sounding narrative description of the patient.\n\n"
        "CRITICAL CONSTRAINTS:\n"
        "1. DO NOT DIAGNOSE: Describe the patient strictly using the provided vitals and facts. Do NOT state a medical diagnosis (e.g., 'cardiogenic shock') unless that exact phrase is present in `approved_clinical_facts`.\n"
        "2. DO NOT INVENT: You are strictly forbidden from generating laboratory values, imaging findings, or new symptoms not explicitly listed in the facts.\n"
        "3. DO NOT EVALUATE: Do not provide hints or judge the correctness of the options.\n"
        "4. OUTPUT FORMAT: Provide the narrative description first, followed by the `pending_question`, and a list of the `available_options`."
    )

    def __init__(self, llm_callable=None):
        """
        llm_callable should be a function that takes (system_prompt: str, user_prompt: str) -> str
        """
        self.llm_callable = llm_callable

    def generate_prompt(self, fact_contract: Dict[str, Any]) -> str:
        # Enforce validation before ever touching the string builder
        FactContractValidator.validate(fact_contract)
        
        user_prompt = f"FACT CONTRACT:\n{json.dumps(fact_contract, indent=2)}\n\nPlease render the narrative."
        return user_prompt

    def render(self, fact_contract: Dict[str, Any]) -> str:
        if not self.llm_callable:
            raise ValueError("No LLM callable provided to NarrativeStylist.")
        
        user_prompt = self.generate_prompt(fact_contract)
        
        # Call the underlying LLM interface
        # For our llama-cpp-python backend, we pass the system prompt and the user prompt
        response = self.llm_callable(self.SYSTEM_PROMPT, user_prompt)
        return response
