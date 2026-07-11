import sys
import os
import json

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from simulation.authoring_agent import AuthoringAgent
from simulation.catalog_manager import list_all_scenarios

def test_workflow():
    print("=== Phase 4A End-to-End Validation ===")
    
    import llm_interface
    
    original_call_llm_json = llm_interface.call_llm_json
    original_call_llm = llm_interface.call_llm

    def mock_call_llm_json(prompt, **kwargs):
        if "Extract the target disease" in prompt:
            return '{"disease": "Hypertension", "audience": "5th-year", "difficulty": "intermediate"}'
        elif "Scenario Brief" in prompt or "Constraint Package" in prompt:
            return '{"disease": "Hypertension", "audience": "5th-year", "difficulty": "intermediate", "competencies": ["mk_1"], "learning_objectives": ["lo_1"], "recommended_evidence_assets": [], "guidelines_used": ["ESC"], "suggested_scenario_pattern": "Linear"}'
        elif "Skeleton to populate" in prompt:
            # We must return the exact skeleton structure back to simulate LLM content population
            import re
            match = re.search(r'Skeleton to populate:\n({.*})', prompt, re.DOTALL)
            if match:
                skel_json = match.group(1).strip()
                try:
                    # In a real scenario, the LLM would replace empty strings with text
                    # Here we just parse what the compiler sent and return it
                    # To prove it worked, we'll inject a prefix into the questions
                    skel = json.loads(skel_json)
                    for nid, node in skel.items():
                        node["question"] = f"MOCKED Question for {nid}"
                        for oid, opt in node.get("options", {}).items():
                            opt["text"] = f"MOCKED Option {oid}"
                    return json.dumps(skel)
                except Exception as e:
                    print("Mock JSON Parse Error:", e)
                    return skel_json
            return "{}"
        else:
            return original_call_llm_json(prompt, **kwargs)

    llm_interface.call_llm_json = mock_call_llm_json
    llm_interface.call_llm = lambda prompt, **kwargs: "# Blueprint\n- Step 1: Presentation\n- Step 2: Diagnosis"
    
    class MockAssembler:
        def __init__(self, *args, **kwargs): pass
        def assemble(self): return {"disease_context": {"disease": "Hypertension"}}
    import simulation.authoring_agent
    simulation.authoring_agent.ConstraintAssembler = MockAssembler

    session_id = "test_session_123"
    agent = AuthoringAgent(session_id)
    
    print("\n[User] Create a 12-step hypertension scenario.")
    response = agent.process_message("Create a 12-step hypertension scenario.")
    print(f"\n[Agent]\n{response}")
    
    print(f"\nState after brief: {agent.state.current_state}")
    
    print("\n[User] Looks good, generate blueprint.")
    response = agent.process_message("Looks good, generate blueprint.")
    print(f"\n[Agent]\n{response}")
    
    print(f"\nState after blueprint: {agent.state.current_state}")
    
    print("\n[User] BUILD DRAFT")
    response = agent.process_message("BUILD DRAFT")
    print(f"\n[Agent]\n{response}")
    
    print(f"\nState after draft: {agent.state.current_state}")
    
    scenario_id = agent.state.generated_scenario_id
    if scenario_id:
        print(f"\nVerifying scenario '{scenario_id}' exists in catalog...")
        scenarios = list_all_scenarios(status_filter="draft")
        found = False
        for s in scenarios:
            if s["id"] == scenario_id:
                found = True
                print(f"[PASS] Found in catalog: {s['title']} ({s['status']})")
                print(f"       Node count: {s.get('node_count')}, Branch count: {s.get('branch_count')}")
                # Print the JSON to prove structure
                import json, os
                from simulation.catalog_manager import LIFECYCLE_DIRS
                filepath = os.path.join(LIFECYCLE_DIRS["draft"], f"{scenario_id}.json")
                with open(filepath, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    print("       Generated JSON Nodes Key type:", type(data.get("nodes")).__name__)
                break
        if not found:
            print("[FAIL] Failed to find scenario in catalog!")
    else:
        print("[FAIL] Draft generation failed, no scenario ID returned.")

if __name__ == "__main__":
    test_workflow()
