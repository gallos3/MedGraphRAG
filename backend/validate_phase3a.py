import sys
import os
import json
from datetime import datetime

# Adjust path to import backend modules
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from database import get_driver, execute_cypher
from graph_builder import setup_constraints
from simulation.scenario_projection import project_scenario_to_neo4j

def run_validation():
    print("=== 1. Setting up Neo4j Constraints ===")
    driver = get_driver()
    setup_constraints(driver)
    
    print("\nVerifying constraints in Neo4j:")
    with driver.session() as session:
        result = session.run("SHOW CONSTRAINTS")
        for record in result:
            print(f" - {record['name']}: {record['labelsOrTypes']} -> {record['properties']}")

    print("\n=== 2. Creating Ontology Nodes ===")
    with driver.session() as session:
        session.run("""
            MERGE (f:Framework {framework_id: 'acgme_im'})
            SET f.name = 'ACGME Internal Medicine Milestones',
                f.version = 'v2'
        """)
        session.run("""
            MERGE (c:Competency {competency_id: 'mk_1'})
            SET c.name = 'Medical Knowledge 1',
                c.description = 'Clinical physiology and pathophysiology'
            MERGE (f:Framework {framework_id: 'acgme_im'})
            MERGE (c)-[:PART_OF]->(f)
        """)
        session.run("""
            MERGE (lo:LearningObjective {objective_id: 'mk_1_1'})
            SET lo.description = 'Identify ECG changes in STEMI',
                lo.bloom_level = 'apply'
            MERGE (c:Competency {competency_id: 'mk_1'})
            MERGE (c)-[:DECOMPOSED_INTO]->(lo)
        """)
    
    print("\nQuerying created Ontology Nodes:")
    print(execute_cypher("MATCH (f:Framework) RETURN f.framework_id, f.name"))
    print(execute_cypher("MATCH (c:Competency) RETURN c.competency_id, c.name"))
    print(execute_cypher("MATCH (lo:LearningObjective) RETURN lo.objective_id, lo.description"))

    print("\n=== 3. Scenario Projection ===")
    # Create a mock scenario JSON
    mock_scenario = {
        "id": "scenario_mock_001",
        "metadata": {
            "title": "Acute STEMI Presentation",
            "difficulty": "intermediate",
            "status": "published",
            "version": 1,
            "disease_focus": "STEMI",
            "assesses_competencies": ["mk_1"],
            "fulfills_objectives": ["mk_1_1"]
        },
        "nodes": [
            {
                "id": "node_dp_001",
                "type": "decision_point",
                "label": "Order initial ECG",
                "linked_entities": [
                    {"label": "Exam", "name": "ECG", "role": "primary"}
                ]
            }
        ]
    }
    
    # We must ensure the "STEMI" disease and "ECG" exam exist first for the MERGE links to match
    with driver.session() as session:
        session.run("MERGE (d:Disease {name: 'STEMI'})")
        session.run("MERGE (e:Exam {name: 'ECG'})")

    success = project_scenario_to_neo4j(mock_scenario, scope="published")
    print(f"Projection successful: {success}")

    print("\n=== 4. ScenarioNode Projection ===")
    print("\nQuerying Scenario Anchor:")
    print(execute_cypher("MATCH (s:Scenario {scenario_id: 'scenario_mock_001'}) RETURN s.scenario_id, s.title, s.status"))
    
    print("\nQuerying ScenarioNode Anchors:")
    print(execute_cypher("MATCH (sn:ScenarioNode {scenario_id: 'scenario_mock_001'}) RETURN sn.node_id, sn.type, sn.label"))

    print("\n=== 5. Relationships ===")
    print("\nTARGETS_DISEASE:")
    print(execute_cypher("MATCH (s:Scenario)-[r:TARGETS_DISEASE]->(d:Disease) RETURN s.scenario_id, type(r), d.name"))
    
    print("\nASSESSES_COMPETENCY:")
    print(execute_cypher("MATCH (s:Scenario)-[r:ASSESSES_COMPETENCY]->(c:Competency) RETURN s.scenario_id, type(r), c.competency_id"))
    
    print("\nBELONGS_TO:")
    print(execute_cypher("MATCH (sn:ScenarioNode)-[r:BELONGS_TO]->(s:Scenario) RETURN sn.node_id, type(r), s.scenario_id"))
    
    print("\nREFERENCES_ENTITY:")
    print(execute_cypher("MATCH (sn:ScenarioNode)-[r:REFERENCES_ENTITY]->(e:Exam) RETURN sn.node_id, type(r), e.name"))

if __name__ == "__main__":
    run_validation()
