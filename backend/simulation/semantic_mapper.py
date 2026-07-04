import json
from typing import Dict, Any

class SemanticMappingContractError(Exception):
    pass

class SemanticMapper:
    """
    Pure Input Mapper. Never evaluates correctness, scoring, or branching.
    Only responsibility: Free text -> Option ID.
    """
    
    ALLOWED_KEYS = {"question", "available_options", "user_input"}
    
    SYSTEM_PROMPT = (
        "You are an NLP Semantic Mapper for a medical simulation.\n"
        "Your ONLY job is to map the user's free-text input to one of the provided available_options.\n"
        "RULES:\n"
        "1. DO NOT evaluate whether the user's action is correct or incorrect.\n"
        "2. DO NOT evaluate medical validity.\n"
        "3. Output ONLY a valid JSON object matching this schema:\n"
        "{\n"
        '  "option_id": "A",\n'
        '  "confidence": 0.95,\n'
        '  "rationale": "Brief reason for the match."\n'
        "}\n"
        "If you cannot find a reasonable match, set confidence to a low value (<0.60)."
    )

    def __init__(self, llm_callable=None):
        self.llm_callable = llm_callable

    def map_input(self, question: str, options: Dict[str, Dict[str, Any]], user_input: str) -> Dict[str, Any]:
        """
        Takes raw inputs, constructs the SemanticMappingContract, validates it,
        and returns the mapped option ID along with confidence thresholds.
        """
        # 1. Build Contract
        contract = {
            "question": question,
            "available_options": {k: v["text"] for k, v in options.items()},
            "user_input": user_input
        }
        
        # 2. Validate Contract
        for key in contract.keys():
            if key not in self.ALLOWED_KEYS:
                raise SemanticMappingContractError(f"Forbidden key '{key}' leaked into mapper.")
                
        forbidden_strings = ["ground_truth", "scoring", "next_node", "physiology"]
        contract_str = json.dumps(contract)
        for fb in forbidden_strings:
            if fb in contract_str:
                raise SemanticMappingContractError(f"CRITICAL LEAK: '{fb}' found in Semantic Mapping Contract.")
                
        # 3. Fast exact match check (Bypass LLM if user just types "A" or "Option A")
        import re
        match = re.search(r'^\s*(option\s+)?([A-Z])\s*$', user_input, re.IGNORECASE)
        if match:
            opt_id = match.group(2).upper()
            if opt_id in contract["available_options"]:
                return {
                    "option_id": opt_id,
                    "confidence": 1.0,
                    "rationale": "Exact explicit option match.",
                    "status": "auto_select"
                }

        # 4. Invoke LLM
        if not self.llm_callable:
            raise ValueError("No LLM callable provided for Semantic Mapper.")
            
        user_prompt = f"CONTRACT:\n{json.dumps(contract, indent=2)}"
        
        try:
            raw_response = self.llm_callable(self.SYSTEM_PROMPT, user_prompt)
            # Find json block
            start_idx = raw_response.find('{')
            end_idx = raw_response.rfind('}') + 1
            if start_idx == -1 or end_idx == 0:
                raise ValueError("No JSON returned from LLM")
                
            response = json.loads(raw_response[start_idx:end_idx])
            
            option_id = response.get("option_id", "")
            confidence = float(response.get("confidence", 0.0))
            rationale = response.get("rationale", "")
            
            # Re-validate option_id
            if option_id not in contract["available_options"]:
                confidence = 0.0
                rationale = f"Hallucinated option ID: {option_id}"
                
            if confidence >= 0.85:
                status = "auto_select"
            elif confidence >= 0.60:
                status = "clarification_required"
            else:
                status = "rejected"
                
            return {
                "option_id": option_id,
                "confidence": confidence,
                "rationale": rationale,
                "status": status
            }
            
        except Exception as e:
            # Fallback on failure
            return {
                "option_id": None,
                "confidence": 0.0,
                "rationale": f"Mapping failed: {str(e)}",
                "status": "rejected"
            }
