# MedGraphRAG

MedGraphRAG is a robust, graph-augmented retrieval and interactive clinical simulation platform designed for medical education, clinical pathway tracking, and automated research reporting.

## 1. Project Overview
MedGraphRAG bridges the gap between static medical guidelines and interactive clinical reasoning. It ingest complex medical texts and guidelines into a Neo4j Knowledge Graph, augmenting a large language model (LLM) with deterministic, evidence-backed context. It supports an immersive "Graph Simulation Runtime" that evaluates clinical decision-making dynamically. 

## 2. Clinical Simulation Workflow
The platform provides a strict, governance-compliant simulation environment where learners are presented with dynamic clinical scenarios (e.g., Acute STEMI).
- **Presentation:** A learner is presented with a patient's vitals, clinical history, and symptoms.
- **Interaction:** The learner interacts via natural language. The Semantic Mapper maps free-text inputs to pre-approved clinical pathways and options.
- **Physiology Integration:** The Physiology Engine dynamically updates patient vitals based on the learner’s interventions or disease progression.
- **Debrief & Tracking:** Every action is immutably logged into a longitudinal competency tracker for detailed post-simulation debriefs and analytics.

## 3. Architecture Overview
MedGraphRAG uses a strict separation of concerns for data governance:
- **Neo4j = Clinical Truth:** Authoritative source for competency mappings, learning objectives, educational frameworks, and scenario metadata.
- **SQLite = Analytics Truth:** Authoritative source for session analytics, longitudinal metrics, and pseudonymized learner telemetry.
- **DashboardAPI:** The integration layer facilitating reads (Join-at-Read architecture) without complex ETL pipelines.

```text
+-------------------+      +-------------------+      +-------------------+
|     Frontend      | <--> |   DashboardAPI    | <--> |   Analytics DB    |
|   (React / Vite)  |      |   (Python/Flask)  |      |    (SQLite)       |
+-------------------+      +-------------------+      +-------------------+
                                     |
                                     v
                           +-------------------+
                           | Knowledge Graph   |
                           |     (Neo4j)       |
                           +-------------------+
```

## 4. Technology Stack
- **Frontend:** React, Vite, TailwindCSS
- **Backend:** Python, Flask, llama-cpp-python
- **Databases:** Neo4j (Knowledge Graph), SQLite (Analytics & Telemetry), FAISS (Vector Store for initial ingestion)
- **Modeling:** Local GGUF models (e.g., Qwen 2.5 3B Instruct) and MiniLM embeddings
- **Reporting:** ReportLab for automated PDF generation

## 5. Core Capabilities
- **Graph-Augmented RAG:** Retrieve accurate medical contexts utilizing Neo4j graph relationships.
- **Dynamic Clinical Simulation:** Scenario progression driven by an internal physiology engine.
- **Longitudinal Competency Tracking:** Tracks learner performance across ACGME-style clinical competencies over time.
- **Automated OSCE Reporting:** Generates comprehensive PDF reports for instructors and learners, detailing decision pathways and evidence adherence.

## 6. Installation
### Prerequisites
- Python 3.10+
- Node.js 18+
- Neo4j Desktop or Neo4j Docker container

```bash
git clone https://github.com/your-org/medgraphrag.git
cd medgraphrag
```

## 7. Environment Configuration
Copy the template configuration and modify it with your local settings. **Never commit the `.env` file.**

```bash
cp .env.template .env
```
Edit `.env` to include your Neo4j credentials, model paths, and API URLs.

## 8. Neo4j Setup
1. Start your Neo4j instance.
2. Ensure the APOC plugin is installed if required for advanced graph algorithms.
3. Update `NEO4J_URI`, `NEO4J_USER`, and `NEO4J_PASSWORD` in your `.env` file.

## 9. Backend Startup
```bash
cd backend
python -m venv .venv
source .venv/bin/activate  # Or .venv\Scripts\activate on Windows
pip install -r requirements.txt

# Start the Flask server
python server.py
```

## 10. Frontend Startup
```bash
cd frontend
npm install
npm run dev
```

## 11. Running Clinical Simulations
By default, the backend operates in `graph` simulation mode. Access the frontend (usually `http://localhost:5173`) and type:
> "Start a simulation for an acute myocardial infarction."

The system will route the request to the Graph Simulation Runtime, load the patient state, and begin the interactive scenario.

## 12. Running Tests
The project maintains rigorous unit and integration tests.
```bash
cd backend
python -m unittest discover
```
To run specific suites:
```bash
python -m unittest test_simulation_routing -v
python -m unittest discover simulation
```

## 13. Analytics & Governance Overview
MedGraphRAG implements strict governance layers. Scenarios include immutable structural hashes (`scenario_hash`) ensuring that analytics generated under specific clinical guidelines remain reproducible even if guidelines change in the future.

## 14. Longitudinal Competency Tracking
Learner progress is mapped against predefined clinical competencies. Learner identities are strictly pseudonymized (via salted HMAC-SHA256) before telemetry is stored in the SQLite analytics database, ensuring FERPA/HIPAA compliance boundaries are respected.

## 15. Screenshots
*(Placeholders for future screenshots)*
- [Screenshot: Interactive Clinical Narrative]
- [Screenshot: Vitals Monitor Panel]
- [Screenshot: Instructor Analytics Dashboard]
- [Screenshot: Generated OSCE PDF Report]

## 16. Current Project Status
### Implemented
- Graph Simulation Runtime
- Physiologic State Engine
- PDF Reporting
- Analytics Layer
- Governance Layer
- Scenario Versioning
- Scenario Hash Tracking
- Research Readiness
- Competency Tracking

### Active Stabilization Work
- Simulation UX Recovery
- Narrative Performance Optimization

## 17. Known Limitations
- The current semantic mapper relies on deterministic local LLM reasoning. High-temperature settings might cause mapping deviations.
- Local model execution (llama-cpp-python) on CPU can introduce startup latency (Cold Start ~10-15s).

## 18. Roadmap
- Phase 12: Advanced Dashboard Expansion and Analytics Visualization.
- Adaptive Learning Engine for personalized scenario generation based on competency deficits.
- Research Export Framework (Parquet support) for bulk clinical pathway analysis.
- Open-source distribution via Zenodo (Post-Hardening).

## 19. Download Required Models
*The repository does not contain lo*al model weights.

Download:

- mo*ndream2-text-model-f16.gguf
- moon*ream2-mmproj-f16.gguf

Place them *n:

backend/models/

Example:

bac*end/models/
├── moondream2-text-mo*el-f16.gguf
└── moondream2-mmproj-*16.gguf
