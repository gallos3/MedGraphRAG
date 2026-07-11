from typing import List, Dict, Any
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from database import get_driver

def search_entities_for_linking(query_term: str, entity_types: List[str] = None, limit: int = 10) -> List[Dict[str, Any]]:
    """
    Supports authoring-time linking by providing autocomplete results from the Neo4j Knowledge Graph.
    
    Args:
        query_term: The partial string to search for (e.g., "Aspir" -> "Aspirin")
        entity_types: Optional list of types to restrict search (e.g., ["Drug", "Disease"])
        limit: Max results to return.
        
    Returns:
        List of matching entities with their neo4j labels.
    """
    driver = get_driver()
    if not driver:
        return []
        
    # Build dynamic labels match if restricted
    labels_match = ""
    if entity_types:
        # e.g., (n:Drug|Disease)
        labels_match = ":" + "|".join(entity_types)
        
    cypher = f"""
        MATCH (n{labels_match})
        WHERE toLower(n.name) CONTAINS toLower($query)
        RETURN labels(n)[0] AS label, n.name AS name
        LIMIT $limit
    """
    
    results = []
    with driver.session() as session:
        records = session.run(cypher, query=query_term, limit=limit)
        for record in records:
            results.append({
                "label": record["label"],
                "name": record["name"]
            })
            
    return results

def get_entity_details(label: str, name: str) -> Dict[str, Any]:
    """Retrieves full details of a specific entity for the authoring evidence panel."""
    driver = get_driver()
    if not driver:
        return {}
        
    cypher = f"""
        MATCH (n:{label} {{name: $name}})
        RETURN properties(n) AS props
    """
    
    with driver.session() as session:
        record = session.run(cypher, name=name).single()
        if record:
            return record["props"]
            
    return {}
