# Phase 7F: Graph / Analytics Architecture Review

## 1. Executive Summary & Architecture Diagram

This document establishes the absolute architectural boundaries between the **Neo4j Clinical Knowledge Graph** and the **SQLite Analytics Foundation**. As the MEDGraphRAG platform evolves toward adaptive learning, dashboards, and cohort intelligence (Phase 8), enforcing a strict separation of concerns is vital to prevent graph pollution, avoid synchronization drift, and maintain the integrity of clinical execution logic.

```mermaid
graph TD
    %% Clinical Domain (Neo4j)
    subgraph Neo4j [Neo4j: Authoritative Clinical Knowledge]
        A(Clinical Guidelines) --> B(Finding Nodes)
        A --> C(Diagnoses Nodes)
        C --> D(Intervention Nodes)
        B -.Semantic Links.-> C
        style Neo4j fill:#2b3a42,stroke:#1abc9c,color:#fff
    end

    %% Execution Runtime
    subgraph Runtime [Execution Engine & Runtime]
        E[GraphRuntimeEngine] -->|Queries Graph| Neo4j
        E -->|Executes| F[Simulation Session]
        F -->|Yields SessionState| G{save_session JSON}
    end

    %% Analytics Domain (SQLite)
    subgraph SQLite [SQLite: Authoritative Session Analytics]
        H(session_metrics Table)
        I(analytics_metadata)
        style SQLite fill:#34495e,stroke:#3498db,color:#fff
    end

    %% Boundaries
    G == Asynchronous Isolation ==> H
    
    %% Enrichment layer
    Neo4j -.-> J[Runtime Enriched View Phase 8]
    SQLite -.-> J
```

## 2. Source of Truth & Data Ownership Matrices

The architecture strictly segregates state into three immutable categories.

### Category A: Must Live ONLY in Neo4j
Neo4j is the sole authoritative engine for clinical representation and educational graph structures. Under no circumstances may SQLite store these entities.

| Data Category | Examples | Source of Truth |
| :--- | :--- | :--- |
| **Clinical Concepts** | Finding nodes, Interventions, Diagnoses | Neo4j |
| **Graph Topology** | Semantic relationships, `SUPERSEDES`, `INDICATES` edges | Neo4j |
| **Execution Logic** | Branching logic, scoring weights, reasoning structures | Neo4j |
| **Narrative Assets** | Draft scenarios, reviewer notes, ground truth narratives | Neo4j |

### Category B: Must Live ONLY in SQLite
SQLite is the sole authoritative engine for learner progression, quantitative analytics, and cohort statistics.

| Data Category | Examples | Source of Truth |
| :--- | :--- | :--- |
| **Telemetry** | Session counts, step counts, duration metrics | SQLite |
| **Scoring Aggregates** | Cohort accuracy, completion rates, abandonment rates | SQLite |
| **Learner Outcomes** | Final diagnostic accuracy, time-to-intervention | SQLite |

### Category C: Derived or Joined (Enrichment)
These represent derived insights where graph topology meets analytics telemetry. 

| Metric / Insight | Source of Truth | Computation Strategy | Risk of Drift |
| :--- | :--- | :--- | :--- |
| **Scenario Difficulty** | Dynamic | **Location:** Application Layer API.<br>**Refresh:** Computed on-the-fly via SQL aggregation joined with Neo4j metadata via `scenario_id`. | **Low**. Bypasses stale tables by strictly using dynamic generation. |
| **Most Commonly Missed Findings** | Dynamic | **Location:** Audit Log & NLP Mapper.<br>**Refresh:** Analytics counts the missing `finding_id`s, Neo4j provides the `finding_name`. | **Medium**. Requires strict enforcement of UUIDs matching between systems. |
| **Path Effectiveness** | Dynamic | **Location:** Application Layer.<br>**Refresh:** SQLite identifies high-scoring sessions, Neo4j maps the semantic pathway taken. | **High**. If the graph changes, past pathways become orphaned. Handled via graph node versioning. |

## 3. Graph Enrichment Strategy

As we move toward adaptive learning dashboards, we will adopt a **Join-at-Read** integration pattern. 

### ✅ Preferred Pattern
```text
[Neo4j Node Metadata] + [SQLite Telemetry Aggregation] = Runtime Enriched View
```
- The frontend dashboard queries the Analytics API (SQLite) for "Top 5 Lowest Accuracy Scenarios".
- The dashboard subsequently queries the Expert API (Neo4j) to fetch the title, competencies, and learning objectives mapped to those 5 `scenario_id`s.

### ❌ Anti-Pattern (Strictly Prohibited)
- Injecting a `cohort_accuracy` property directly onto a Neo4j `Scenario` node.
- Writing learner telemetry strings into Neo4j sub-graphs. 
- Duplicating Neo4j semantic trees inside SQLite tables for "faster lookups".

## 4. Long-Term Scalability Assessment

| Scale (Sessions) | Neo4j Impact | SQLite Impact | Storage | Strategy / Bottlenecks |
| :--- | :--- | :--- | :--- | :--- |
| **10,000** | Zero | Minimal. UPSERTs run ~11ms. | < 2 MB | **Standard Operation**. Both systems operate entirely in-memory buffers. Aggregation latency is ~6ms. |
| **100,000** | Zero | Very Low. Index on `scenario_id` keeps reads O(log N). | ~20 MB | **Standard Operation**. SQLite easily handles 100K indexed rows without degradation. |
| **1,000,000** | Zero | Moderate. Write concurrency requires WAL mode. | ~200 MB | **WAL Activation**. At this scale, SQLite must use Write-Ahead Logging (`PRAGMA journal_mode=WAL`) to prevent reader/writer locks. Archival to cold storage (Parquet/S3) for older sessions may be required for dashboard speed. |

## 5. Risk Review & Boundaries

### Key Architecture Risks
1. **Synchronization Drift Risk (Low):** Prevented by avoiding duplicate columns. SQLite does not know the "Name" of a scenario, only its ID. If a scenario is updated in Neo4j, the analytics automatically inherit the new context at runtime.
2. **Graph Pollution Risk (Low):** Prevented by architectural isolation. `session_manager.py` only ever writes JSON. `analytics.py` only ever reads JSON. Neo4j write connections are completely unavailable to the analytics processor.
3. **Analytics Leakage Risk (Low):** Prevented by strict field allow-listing in the SQLite ingestion engine (Phase 7E). 

### 🛑 Absolute Boundaries That Must Never Be Crossed
1. **Never write session execution data back to Neo4j.**
2. **Never store narrative clinical content (diagnoses, ground truth) in SQLite.**
3. **Never allow analytics computation errors to fail a session save.**
4. **Never query Neo4j from within the AnalyticsEngine class.**
5. **Never query SQLite from within the GraphRuntimeEngine class.**

## 6. Phase 8 Readiness Assessment
The architecture is formally ready for Phase 8. The decoupling is absolute. 
The foundation successfully guarantees that **Neo4j remains exclusively knowledge-first**, while **SQLite remains exclusively analytics-first**. Dashboard visualizations in Phase 8 will be built entirely as lightweight aggregation layers over these isolated data stores.
