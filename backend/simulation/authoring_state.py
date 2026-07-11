from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional

class ScenarioBrief(BaseModel):
    disease: str
    audience: str
    difficulty: str
    competencies: List[str] = Field(default_factory=list)
    learning_objectives: List[str] = Field(default_factory=list)
    recommended_evidence_assets: List[str] = Field(default_factory=list)
    guidelines_used: List[str] = Field(default_factory=list)
    suggested_scenario_pattern: Optional[str] = None

class BlueprintVersion(BaseModel):
    version_id: int
    content: str  # Markdown text
    approved: bool = False

class AuthoringState(BaseModel):
    session_id: str
    current_state: str = "IDLE"  # IDLE, BRIEFING, BLUEPRINTING, DRAFTING, COMPLETED
    
    # Input params
    target_disease: Optional[str] = None
    target_audience: Optional[str] = None
    requested_difficulty: Optional[str] = None
    
    # GraphRAG constraint package
    constraint_package: Optional[Dict[str, Any]] = None
    
    # Generation steps
    current_brief: Optional[ScenarioBrief] = None
    blueprint_version_history: List[BlueprintVersion] = Field(default_factory=list)
    approval_status: bool = False
    
    generated_scenario_id: Optional[str] = None
