import json
from typing import Dict, Any, Tuple
from simulation.authoring_state import AuthoringState, ScenarioBrief, BlueprintVersion
from simulation.constraint_assembler import ConstraintAssembler
from llm_interface import call_llm, call_llm_json
from database import get_driver
import uuid

# In-memory store for authoring sessions
_sessions: Dict[str, AuthoringState] = {}

def get_authoring_state(session_id: str) -> AuthoringState:
    if session_id not in _sessions:
        _sessions[session_id] = AuthoringState(session_id=session_id)
    return _sessions[session_id]

class AuthoringAgent:
    """Core FSM for Phase 4A Conversational Draft Creation."""
    
    def __init__(self, session_id: str):
        self.state = get_authoring_state(session_id)

    def process_message(self, message: str) -> str:
        msg_lower = message.lower()
        
        # Explicit approval trigger
        if "build draft" in msg_lower or self.state.current_state == "AWAITING_APPROVAL" and ("yes" in msg_lower or "approve" in msg_lower or "looks good" in msg_lower):
            if self.state.current_state in ["REVIEWING_BLUEPRINT", "AWAITING_APPROVAL"]:
                return self._generate_draft()
            else:
                return "I need to generate a Blueprint before we can build a draft. Please specify the disease and audience."

        if self.state.current_state == "IDLE":
            return self._handle_idle(message)
            
        elif self.state.current_state == "BRIEFING":
            return self._handle_briefing(message)
            
        elif self.state.current_state == "REVIEWING_BLUEPRINT":
            return self._handle_reviewing(message)

        elif self.state.current_state == "COMPLETED":
            return f"Draft created! You can open it in the Graph Editor. ID: {self.state.generated_scenario_id}"
            
        return "I'm not sure how to proceed. Let's start over. What scenario would you like to create?"

    def _handle_idle(self, message: str) -> str:
        """Extracts intent and triggers GraphRAG retrieval."""
        prompt = f"""
        Extract the target disease, audience, and difficulty from the user's request.
        Request: "{message}"
        Return ONLY valid JSON with keys: "disease" (string or null), "audience" (string or null), "difficulty" (string or null).
        """
        response_str = call_llm_json(prompt, max_tokens=150)
        try:
            data = json.loads(response_str)
            disease = data.get("disease")
            
            if not disease:
                return "I couldn't identify a specific medical topic or disease in your request. Could you clarify what scenario you'd like to create?"
            
            self.state.target_disease = disease
            self.state.target_audience = data.get("audience", "Medical Students")
            self.state.requested_difficulty = data.get("difficulty", "intermediate")
            
            self.state.current_state = "ASSEMBLING_CONTEXT"
            return self._run_graphrag_and_brief()
            
        except Exception as e:
            return "Failed to parse scenario parameters. Please try rephrasing."

    def _run_graphrag_and_brief(self) -> str:
        """Runs the ConstraintAssembler and generates the Scenario Brief."""
        assembler = ConstraintAssembler(
            disease_name=self.state.target_disease,
            difficulty=self.state.requested_difficulty
        )
        self.state.constraint_package = assembler.assemble()
        
        # Generate Scenario Brief
        sys_prompt = "You are a medical education designer. Create a brief structured outline based on the constraints."
        prompt = f"""
        Constraint Package: {json.dumps(self.state.constraint_package)}
        Target Audience: {self.state.target_audience}
        Target Difficulty: {self.state.requested_difficulty}
        
        Generate a Scenario Brief JSON with keys: disease, audience, difficulty, competencies (list), learning_objectives (list), recommended_evidence_assets (list), guidelines_used (list), suggested_scenario_pattern.
        """
        brief_json_str = call_llm_json(prompt, max_tokens=500, system_prompt=sys_prompt)
        try:
            brief_dict = json.loads(brief_json_str)
            self.state.current_brief = ScenarioBrief(**brief_dict)
            self.state.current_state = "BRIEFING"
            
            return f"### Scenario Brief Created\n**Disease:** {self.state.current_brief.disease}\n**Audience:** {self.state.current_brief.audience}\n**Competencies:** {', '.join(self.state.current_brief.competencies)}\n\nWould you like to refine this brief, or should I generate the full Blueprint?"
        except Exception as e:
            return f"Error generating brief: {e}"

    def _handle_briefing(self, message: str) -> str:
        """Handles user feedback on the Brief or transitions to Blueprint."""
        if "generate" in message.lower() or "blueprint" in message.lower() or "proceed" in message.lower() or "looks good" in message.lower():
            self.state.current_state = "DRAFTING_BLUEPRINT"
            return self._generate_blueprint()
        else:
            # For simplicity in this demo, just append to constraints and regenerate brief
            return "Noted. Regenerating brief with your feedback... (Feature stub for brief editing). Please type 'generate blueprint' to proceed."

    def _generate_blueprint(self, user_modifications: str = "") -> str:
        sys_prompt = "You are an expert clinical scenario author. Write a structured markdown Blueprint."
        prompt = f"""
        Scenario Brief: {self.state.current_brief.json()}
        Constraint Package (Must strictly follow): {json.dumps(self.state.constraint_package)}
        User Modifications: {user_modifications}
        
        Generate a Markdown Blueprint containing:
        - Clinical Flow (steps)
        - Branching logic (correct/incorrect paths)
        - Evidence placement
        - Competency coverage
        - Outcome paths
        """
        blueprint_md = call_llm(prompt, max_tokens=1000, system_prompt=sys_prompt)
        
        new_version_id = len(self.state.blueprint_version_history) + 1
        new_version = BlueprintVersion(version_id=new_version_id, content=blueprint_md)
        self.state.blueprint_version_history.append(new_version)
        
        self.state.current_state = "REVIEWING_BLUEPRINT"
        
        return f"{blueprint_md}\n\n---\n*Blueprint v{new_version_id} generated. You can refine it, or reply **BUILD DRAFT** to generate the final scenario.*"

    def _handle_reviewing(self, message: str) -> str:
        """User refines the blueprint."""
        return self._generate_blueprint(user_modifications=message)

    def _generate_draft(self) -> str:
        """Validates blueprint and generates final Scenario JSON."""
        latest_blueprint = self.state.blueprint_version_history[-1]
        latest_blueprint.approved = True
        self.state.approval_status = True
        self.state.current_state = "GENERATING_DRAFT"
        
        from simulation.scenario_compiler import ScenarioCompiler
        
        try:
            compiler = ScenarioCompiler(
                blueprint_md=latest_blueprint.content,
                constraint_package=self.state.constraint_package,
                brief=self.state.current_brief
            )
            compiled_graph = compiler.compile()
            
            scenario_id = f"scenario_draft_{uuid.uuid4().hex[:8]}"
            title = self.state.current_brief.disease + " Scenario"
            
            from simulation.catalog_manager import create_blank_draft, update_draft
            create_blank_draft(scenario_id, title, actor="Conversational Agent")
            
            update_payload = {
                "nodes": compiled_graph["nodes"],
                "start_node": compiled_graph["start_node"]
            }
            update_draft(scenario_id, update_payload, actor="Conversational Agent")
            
            # Project to Neo4j as a draft anchor
            from simulation.catalog_manager import get_scenario
            full_draft = get_scenario(scenario_id)
            try:
                from simulation.scenario_projection import project_scenario_to_neo4j
                if full_draft and "raw_json" in full_draft:
                    project_scenario_to_neo4j(full_draft["raw_json"], scope="draft")
            except Exception as e:
                print(f"Warning: Failed to project draft to neo4j: {e}")
            
            self.state.generated_scenario_id = scenario_id
            self.state.current_state = "COMPLETED"
            return f"**Draft created successfully!**\n\nScenario ID: `{scenario_id}`\n\n[Open in Graph Editor?](#/editor/{scenario_id})"
            
        except Exception as e:
            self.state.current_state = "REVIEWING_BLUEPRINT"
            return f"Failed to compile draft JSON: {str(e)}. Please try building the draft again."


