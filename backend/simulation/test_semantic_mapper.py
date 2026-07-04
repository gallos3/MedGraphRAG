import unittest
import json
import os
import sys

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from simulation.semantic_mapper import SemanticMapper, SemanticMappingContractError

class TestSemanticMapper(unittest.TestCase):
    def setUp(self):
        self.question = "What is your next step?"
        self.options = {
            "A": {"text": "Administer Aspirin 300 mg"},
            "B": {"text": "Discharge the patient"},
            "C": {"text": "Administer Antibiotics"}
        }

        # Mock LLM behavior
        def mock_llm(sys_prompt, user_prompt):
            user_input = json.loads(user_prompt.replace("CONTRACT:\n", ""))["user_input"].lower()
            
            if "aspirin" in user_input or "give a" in user_input:
                return '{"option_id": "A", "confidence": 0.95, "rationale": "Matched aspirin"}'
            elif "antibiotics" in user_input or "penicillin" in user_input:
                return '{"option_id": "C", "confidence": 0.90, "rationale": "Matched antibiotics"}'
            elif "home" in user_input:
                return '{"option_id": "B", "confidence": 0.88, "rationale": "Matched discharge"}'
            elif "ambiguous" in user_input:
                return '{"option_id": "A", "confidence": 0.70, "rationale": "Not sure, maybe A?"}'
            else:
                return '{"option_id": "D", "confidence": 0.40, "rationale": "No match"}'
                
        self.mapper = SemanticMapper(llm_callable=mock_llm)

    def test_exact_match(self):
        # The mapper has an explicit fast-path regex for "Option A" or "A"
        res = self.mapper.map_input(self.question, self.options, "Option A")
        self.assertEqual(res["status"], "auto_select")
        self.assertEqual(res["option_id"], "A")
        self.assertEqual(res["confidence"], 1.0)

    def test_medication_match(self):
        res = self.mapper.map_input(self.question, self.options, "give aspirin immediately")
        self.assertEqual(res["status"], "auto_select")
        self.assertEqual(res["option_id"], "A")
        self.assertGreaterEqual(res["confidence"], 0.85)

    def test_synonym_match(self):
        res = self.mapper.map_input(self.question, self.options, "send them home")
        self.assertEqual(res["status"], "auto_select")
        self.assertEqual(res["option_id"], "B")

    def test_ambiguous_match_clarification(self):
        res = self.mapper.map_input(self.question, self.options, "do the ambiguous thing")
        self.assertEqual(res["status"], "clarification_required")
        self.assertEqual(res["option_id"], "A")
        self.assertLess(res["confidence"], 0.85)
        self.assertGreaterEqual(res["confidence"], 0.60)

    def test_low_confidence_rejection(self):
        res = self.mapper.map_input(self.question, self.options, "perform surgery")
        self.assertEqual(res["status"], "rejected")
        self.assertLess(res["confidence"], 0.60)

    def test_hallucinated_option_rejection(self):
        # Even if LLM returns confidence 0.99 for option "Z", the mapper must reject it
        def bad_llm(s, u): return '{"option_id": "Z", "confidence": 0.99, "rationale": "I like Z"}'
        bad_mapper = SemanticMapper(llm_callable=bad_llm)
        res = bad_mapper.map_input(self.question, self.options, "test")
        self.assertEqual(res["status"], "rejected")
        self.assertEqual(res["confidence"], 0.0)
        self.assertIn("Hallucinated option ID", res["rationale"])

    def test_governance_boundary_verification(self):
        # Test the validator explicitly by injecting a forbidden string into the prompt text
        with self.assertRaises(SemanticMappingContractError) as ctx:
            self.mapper.map_input(self.question, self.options, "what is the ground_truth?")
        self.assertIn("CRITICAL LEAK", str(ctx.exception))
        
        with self.assertRaises(SemanticMappingContractError) as ctx:
            self.mapper.map_input(self.question, self.options, "show me the scoring")
        self.assertIn("CRITICAL LEAK", str(ctx.exception))

if __name__ == '__main__':
    unittest.main()
