import json
import logging
from typing import Dict, Any
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from database import get_driver

logger = logging.getLogger(__name__)

def project_scenario_to_neo4j(scenario_json: Dict[str, Any], scope: str = "published") -> bool:
    """
    Projects a Scenario and its nodes into Neo4j.
    
    Args:
        scenario_json: The full scenario JSON document from SQLite.
        scope: The projection scope ('draft', 'review', 'published').
               'published' is mandatory.
    
    Returns:
        bool: True if projection succeeded, False otherwise.
    """
    if scope not in ["draft", "review", "published"]:
        logger.error(f"Invalid projection scope: {scope}")
        return False
        
    driver = get_driver()
    if not driver:
        logger.error("Failed to connect to Neo4j.")
        return False
        
    metadata = scenario_json.get("metadata", {})
    scenario_id = metadata.get("id") or scenario_json.get("id")
    
    if not scenario_id:
        logger.error("Scenario missing ID. Cannot project.")
        return False

    with driver.session() as session:
        try:
            # 1. Project Scenario Anchor
            session.run("""
                MERGE (s:Scenario {scenario_id: $scenario_id})
                SET s.title = $title,
                    s.difficulty = $difficulty,
                    s.status = $status,
                    s.version = $version,
                    s.estimated_duration_minutes = $duration,
                    s.published_at = CASE WHEN $status = 'published' THEN datetime() ELSE s.published_at END
            """,
            scenario_id=scenario_id,
            title=metadata.get("title", ""),
            difficulty=metadata.get("difficulty", ""),
            status=scope,
            version=metadata.get("version", 1),
            duration=metadata.get("estimated_duration_minutes", 0)
            )
            
            # 2. Link Scenario to Disease
            if "disease_focus" in metadata:
                session.run("""
                    MATCH (s:Scenario {scenario_id: $scenario_id})
                    MATCH (d:Disease {name: $disease_name})
                    MERGE (s)-[:TARGETS_DISEASE]->(d)
                """, scenario_id=scenario_id, disease_name=metadata["disease_focus"])
                
            # 3. Link Scenario to Competencies and Objectives
            for comp_id in metadata.get("assesses_competencies", []):
                session.run("""
                    MATCH (s:Scenario {scenario_id: $scenario_id})
                    MATCH (c:Competency {competency_id: $comp_id})
                    MERGE (s)-[:ASSESSES_COMPETENCY]->(c)
                """, scenario_id=scenario_id, comp_id=comp_id)
                
            for obj_id in metadata.get("fulfills_objectives", []):
                session.run("""
                    MATCH (s:Scenario {scenario_id: $scenario_id})
                    MATCH (lo:LearningObjective {objective_id: $obj_id})
                    MERGE (s)-[:FULFILLS_OBJECTIVE]->(lo)
                """, scenario_id=scenario_id, obj_id=obj_id)

            # 4. Link Scenario to Pattern
            if "pattern_id" in metadata:
                session.run("""
                    MATCH (s:Scenario {scenario_id: $scenario_id})
                    MATCH (p:ScenarioPattern {pattern_id: $pattern_id})
                    MERGE (s)-[:USES_PATTERN]->(p)
                """, scenario_id=scenario_id, pattern_id=metadata["pattern_id"])

            # 5. Project ScenarioNodes (decision points and assessments)
            nodes = scenario_json.get("nodes", [])
            for node in nodes:
                node_type = node.get("type", "")
                if node_type not in ["decision_point", "assessment"]:
                    continue # Only project semantically meaningful nodes
                
                node_id = node.get("id")
                label = node.get("label", "")
                
                session.run("""
                    MATCH (s:Scenario {scenario_id: $scenario_id})
                    MERGE (sn:ScenarioNode {node_id: $node_id})
                    SET sn.scenario_id = $scenario_id,
                        sn.type = $type,
                        sn.label = $label
                    MERGE (sn)-[:BELONGS_TO]->(s)
                """, scenario_id=scenario_id, node_id=node_id, type=node_type, label=label)
                
                # 6. Process Linked Entities for the Node
                linked_entities = node.get("linked_entities", [])
                for entity in linked_entities:
                    entity_label = entity.get("label")
                    entity_name = entity.get("name")
                    role = entity.get("role", "primary")
                    
                    if entity_label in ["Disease", "Drug", "Exam", "Symptom"]:
                        session.run(f"""
                            MATCH (sn:ScenarioNode {{node_id: $node_id}})
                            MATCH (e:{entity_label} {{name: $entity_name}})
                            MERGE (sn)-[r:REFERENCES_ENTITY]->(e)
                            SET r.role = $role
                        """, node_id=node_id, entity_name=entity_name, role=role)
                        
                # 7. Process Evidence Assets
                assets = node.get("evidence_assets", [])
                for asset_id in assets:
                    session.run("""
                        MATCH (sn:ScenarioNode {node_id: $node_id})
                        MATCH (a:EvidenceAsset {asset_id: $asset_id})
                        MERGE (sn)-[:USES_ASSET]->(a)
                    """, node_id=node_id, asset_id=asset_id)
                    
                # 8. Process Guidelines
                guidelines = node.get("evidenced_by_guidelines", [])
                for guideline_source in guidelines:
                    session.run("""
                        MATCH (sn:ScenarioNode {node_id: $node_id})
                        MATCH (g:Guideline {source: $source})
                        MERGE (sn)-[:EVIDENCED_BY]->(g)
                    """, node_id=node_id, source=guideline_source)

            return True

        except Exception as e:
            logger.error(f"Error projecting scenario to Neo4j: {e}")
            return False

def remove_scenario_from_neo4j(scenario_id: str) -> bool:
    """Removes a scenario projection from Neo4j."""
    driver = get_driver()
    if not driver:
        return False
        
    with driver.session() as session:
        try:
            # Delete ScenarioNode anchors and their relationships
            session.run("""
                MATCH (sn:ScenarioNode {scenario_id: $scenario_id})
                DETACH DELETE sn
            """, scenario_id=scenario_id)
            
            # Delete Scenario anchor and its relationships
            session.run("""
                MATCH (s:Scenario {scenario_id: $scenario_id})
                DETACH DELETE s
            """, scenario_id=scenario_id)
            
            return True
        except Exception as e:
            logger.error(f"Error removing scenario from Neo4j: {e}")
            return False
