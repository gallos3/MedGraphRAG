# MEDGraphRAG - Phase 6: Autonomous Authoring Pipeline Architecture

The Authoring Pipeline is an offline, multi-agent LLM system designed to autonomously generate high-fidelity, schema-compliant medical simulation graphs. This revised architecture integrates aggressive adversarial validation and strict evidence hierarchies to ensure clinical safety before human review.

## User Review Required

> [!IMPORTANT]
> Please review this revised architecture for the Authoring Pipeline. Your approval is required before any code is implemented.

## 1. Architecture Diagram

```mermaid
graph TD
    %% Input Sources
    RAG[(Medical RAG Corpus)]
    KG[(Neo4j Graph)]
    PUB[(PubMed Index)]
    GUIDE[(Cardio Guidelines)]
    
    %% Authoring Pipeline Agents
    subgraph Multi-Agent Authoring Pipeline
        INPUT[Authoring Prompt] --> EXTRACTOR[1. Evidence Extractor]
        
        RAG --> EXTRACTOR
        KG --> EXTRACTOR
        PUB --> EXTRACTOR
        GUIDE --> EXTRACTOR
        
        EXTRACTOR --> RANKER[2. Evidence Ranking Layer]
        RANKER --> TRUTH[3. Structured Clinical Truth Builder]
        TRUTH --> GENERATOR[4. Node & Option Generation]
        
        GENERATOR --> ADVERSARY[5. Adversarial Medical Reviewer]
        
        %% Feedback Loops
        ADVERSARY -->|Finds Clinical/Citation Flaw| GENERATOR
        
        ADVERSARY -->|Passes Clinical Review| COMPILER[6. Graph Validator Loop]
        COMPILER -->|Schema Errors| GENERATOR
        
        COMPILER -->|Valid Draft| DRAFT[(Draft JSON Storage)]
    end

    %% Expert Review
    subgraph Expert Review Workflow
        DRAFT --> REVIEW_UI[Expert Dashboard]
        REVIEW_UI -->|Approve/Reject Evidence, Tweak Scores| FINAL[(Approved Scenarios)]
    end
```

## 2. Pipeline Stages: Inputs, Outputs, and Guardrails

### Stage 1: Evidence Extractor
- **Inputs:** Authoring prompt (e.g., "Create an NSTEMI case"). Local corpus DBs.
- **Outputs:** Raw collection of text chunks, guideline passages, and graph relationships.
- **Guardrails:** Must only return data physically residing in the vector/graph DBs. Hallucinated search results are immediately purged.

### Stage 2: Evidence Ranking Layer (New)
- **Inputs:** Unsorted evidence from Stage 1.
- **Outputs:** A structured, hierarchical dictionary ranking evidence based on clinical authority. Crucially, generates a standalone **Evidence Report JSON** (documenting primary, secondary, and conflicting evidence with `source_type`, `passage_id`, `rank`, and `rationale`). This report is stored alongside every generated draft scenario for human expert review.
- **Guardrails:** The layer strictly enforces that every piece of evidence retains its original, verifiable `passage_id` and `source_type`. Evidence lacking a verifiable source is dropped.

### Stage 3: Structured Clinical Truth Builder (New)
- **Inputs:** Top-ranked evidence and the authoring prompt.
- **Outputs:** The definitive `ground_truth` JSON block (true diagnosis, severity, culprit lesion, hidden findings) and the `educational_framework` (learning objectives, competency mappings).
- **Guardrails:** The generated `ground_truth` must explicitly map to the #1 ranked primary evidence. It establishes the immutable "reality" of the patient that downstream agents cannot alter.

### Stage 4: Node & Option Generation (Clinical Author & Contrarian)
- **Inputs:** `ground_truth`, ranked evidence hierarchy.
- **Outputs:** Chronological nodes (`clinical_state`), options, scoring arrays, and competing `evidence_pathways`.
- **Guardrails:** 
  - **Clinical Safety:** Options must be medically coherent within the `ground_truth` framework. 
  - **Contrarian Rule:** The agent is forced to generate plausible distractors backed by lower-ranked evidence (e.g., PubMed trials) while attaching top-tier evidence to the correct path, simulating real-world guideline conflicts.

### Stage 5: Adversarial Medical Reviewer (New)
- **Inputs:** The raw JSON draft generated in Stage 4.
- **Outputs:** Either a "PASS" signal or a detailed critique array triggering a regeneration loop.
- **Guardrails:** This is an independent LLM agent with a heavily specialized prompt. It actively tries to "break" the scenario by finding:
  - Hallucinated citations or mismatched `passage_id`s.
  - Logical contradictions in the patient's vitals trajectory.
  - Scoring biases (e.g., heavily penalizing an option that is actually supported by an ACC/AHA guideline).

### Stage 6: Graph Assembler & Validator
- **Inputs:** The JSON draft that survived the Adversarial Reviewer.
- **Outputs:** Final JSON file written to the `draft/` folder.
- **Guardrails:** Runs the hardcoded Python `graph_validator.py`. Enforces absolute schema compliance (types, required keys, reachability) with zero LLM hallucination risk.

## 3. Expert Review Workflow
Because the pipeline is restricted to producing scenarios with `"validation_status": "draft"`, human experts remain the ultimate gatekeepers. 

The expert uses an interface to:
1. Review the Adversarial Medical Reviewer's report.
2. Toggle individual `evidence_pathways` to `"approved"` or `"rejected"`.
3. Elevate the entire scenario to `"approved"`, rendering it live for the Trainee UI.
