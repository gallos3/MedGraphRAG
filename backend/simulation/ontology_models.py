from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# PEDAGOGICAL LAYER
# ---------------------------------------------------------------------------
class Framework(BaseModel):
    """A competency framework (e.g., EPA, CanMEDS, ACGME)."""
    framework_id: str
    name: str
    description: Optional[str] = None
    version: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)

class Competency(BaseModel):
    """A discrete clinical skill or cognitive ability."""
    competency_id: str
    name: str
    description: str
    domain: Optional[str] = None
    bloom_level: Optional[str] = None # remember | understand | apply | analyze | evaluate | create
    source_framework: Optional[str] = None
    framework_code: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)

class LearningObjective(BaseModel):
    """A measurable outcome statement tied to a competency."""
    objective_id: str
    description: str
    bloom_level: Optional[str] = None
    assessment_type: Optional[str] = None # MCQ | scenario_decision | skill_demonstration
    created_at: datetime = Field(default_factory=datetime.utcnow)

# ---------------------------------------------------------------------------
# BRIDGE LAYER (EVIDENCE)
# ---------------------------------------------------------------------------
class EvidenceAsset(BaseModel):
    """A reusable clinical artifact stored externally (e.g., ECG strip, lab panel)."""
    asset_id: str
    type: str # ECG | lab_panel | imaging | history_template | physical_exam
    description: str
    file_path: Optional[str] = None
    content_json: Optional[str] = None # stringified JSON for structured data like lab values
    normal_variant: bool = False
    created_at: datetime = Field(default_factory=datetime.utcnow)

# ---------------------------------------------------------------------------
# SCENARIO PATTERNS
# ---------------------------------------------------------------------------
class ScenarioPattern(BaseModel):
    """Captures graph motifs, branching archetypes, and outcome patterns."""
    pattern_id: str
    name: str
    description: str
    motif_type: str # linear | branch | funnel | loop | complex
    complexity: str # low | medium | high
    created_at: datetime = Field(default_factory=datetime.utcnow)

# ---------------------------------------------------------------------------
# BRIDGE LAYER (SCENARIO ANCHORS)
# ---------------------------------------------------------------------------
class ScenarioAnchor(BaseModel):
    """A lightweight projection of a Scenario in Neo4j."""
    scenario_id: str
    title: str
    difficulty: Optional[str] = None
    status: str
    version: int
    estimated_duration_minutes: Optional[int] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    published_at: Optional[datetime] = None

class ScenarioNodeAnchor(BaseModel):
    """A lightweight projection of specific Scenario Nodes (e.g., decision points, assessments) in Neo4j."""
    node_id: str
    scenario_id: str
    type: str # decision_point | assessment
    label: str
    sequence_order: Optional[int] = None
