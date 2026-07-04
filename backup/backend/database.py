"""
Simple3 - Database Module
Neo4j connection, query execution, and result formatting.
"""

import json
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple, Union
from neo4j import GraphDatabase

from config import NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD, BASE_DIR

# =============================================================================
# NEO4J CONNECTION
# =============================================================================
_driver = None

def get_driver():
    """Singleton pattern for Neo4j driver."""
    global _driver
    if _driver is None:
        _driver = GraphDatabase.driver(
            NEO4J_URI, 
            auth=(NEO4J_USER, NEO4J_PASSWORD)
        )
    return _driver

def close_driver():
    """Close the Neo4j driver connection."""
    global _driver
    if _driver:
        _driver.close()
        _driver = None

# =============================================================================
# SCHEMA
# =============================================================================
def get_schema() -> str:
    """Επιστρέφει το schema της βάσης."""
    driver = get_driver()
    with driver.session() as session:
        result = session.run("CALL db.schema.visualization()")
        record = result.single()
        
        if not record:
            return "Δεν βρέθηκε schema."
        
        nodes = record["nodes"]
        rels = record["relationships"]
        
        node_labels = sorted({next(iter(n.labels)) for n in nodes})
        
        relationship_types = []
        for rel in rels:
            start_label = next(iter(rel.start_node.labels))
            end_label = next(iter(rel.end_node.labels))
            rel_type = rel.type
            relationship_types.append(f"(:{start_label})-[:{rel_type}]->(:{end_label})")
        
        schema_text = "Κόμβοι:\n"
        schema_text += "\n".join(f"- :{label}" for label in node_labels)
        schema_text += "\n\nΣχέσεις:\n"
        schema_text += "\n".join(f"- {rel}" for rel in relationship_types)
        
        return schema_text

# =============================================================================
# PREDEFINED QUERIES
# =============================================================================
_predefined_queries = None

def load_predefined_queries() -> Dict:
    """Load predefined queries from JSON file."""
    global _predefined_queries
    if _predefined_queries is None:
        queries_path = BASE_DIR / "predefined_queries.json"
        with open(queries_path, encoding="utf-8") as f:
            data = json.load(f)
        
        # Handle both formats:
        # Format 1: {"queries": [...]}
        # Format 2: [...] (direct list)
        if isinstance(data, dict) and "queries" in data:
            queries_list = data["queries"]
        elif isinstance(data, list):
            queries_list = data
        else:
            queries_list = []
        
        # Normalize field names (query -> cypher, question -> description)
        _predefined_queries = {}
        for q in queries_list:
            query_id = str(q.get("id", ""))
            normalized = {
                "id": query_id,
                "cypher": q.get("cypher") or q.get("query", ""),
                "description": q.get("description") or q.get("question") or q.get("questions", [""])[0] if isinstance(q.get("questions"), list) else q.get("question", ""),
                "graph": q.get("graph", False)
            }
            _predefined_queries[query_id] = normalized
        
        print(f"📚 Loaded {len(_predefined_queries)} predefined queries")
    
    return _predefined_queries

def get_predefined_query(query_id: Union[int, str]) -> Optional[Dict]:
    """Get a predefined query by ID."""
    queries = load_predefined_queries()
    return queries.get(str(query_id))

def get_all_predefined_queries() -> List[Dict]:
    """Get all predefined queries as a list."""
    queries = load_predefined_queries()
    return list(queries.values())

# =============================================================================
# QUERY EXECUTION
# =============================================================================
def execute_cypher(
    query: str, 
    params: Optional[Dict] = None,
    format_output: bool = True
) -> Union[str, List[Dict]]:
    """
    Execute a Cypher query and return results.
    
    Args:
        query: Cypher query string
        params: Query parameters
        format_output: If True, return formatted string; if False, return raw records
    
    Returns:
        Formatted string or list of record dictionaries
    """
    driver = get_driver()
    params = params or {}
    
    try:
        with driver.session() as session:
            result = session.run(query, params)
            records = [dict(record) for record in result]
            
            if format_output:
                return format_result(records)
            return records
    except Exception as e:
        return f"❌ Σφάλμα εκτέλεσης: {str(e)}"

def replace_entity_in_query(query: str, entity_value: str) -> str:
    """Replace $name placeholder with actual entity value."""
    return query.replace("$name", f'"{entity_value}"')

# =============================================================================
# RESULT FORMATTING
# =============================================================================
def make_serializable(obj: Any) -> Any:
    """Convert Neo4j types to JSON-serializable Python types."""
    if isinstance(obj, (date, datetime)):
        return obj.isoformat()
    if hasattr(obj, '__iter__') and not isinstance(obj, (str, dict)):
        return [make_serializable(item) for item in obj]
    if isinstance(obj, dict):
        return {k: make_serializable(v) for k, v in obj.items()}
    return obj

def format_result(records: List[Dict]) -> str:
    """
    Format query results into a readable string.
    Handles various result patterns.
    """
    if not records:
        return "Δεν βρέθηκαν αποτελέσματα."
    
    # Pattern 1: Single count value
    if len(records) == 1 and len(records[0]) == 1:
        key, value = next(iter(records[0].items()))
        if isinstance(value, (int, float)):
            return f"🔢 {key}: {value:,}".replace(",", ".")
    
    # Pattern 2: Single record with few fields
    if len(records) == 1 and len(records[0]) <= 3:
        record = records[0]
        parts = [f"**{k}**: {make_serializable(v)}" for k, v in record.items()]
        return " | ".join(parts)
    
    # Pattern 3: List of names/values
    if len(records) <= 20 and all(len(r) == 1 for r in records):
        key = next(iter(records[0].keys()))
        values = [str(make_serializable(r[key])) for r in records]
        return f"📋 {key} ({len(values)} αποτελέσματα):\n" + "\n".join(f"  • {v}" for v in values)
    
    # Pattern 4: Table-like results
    if len(records) <= 50:
        lines = []
        for i, record in enumerate(records, 1):
            parts = [f"{k}: {make_serializable(v)}" for k, v in record.items()]
            lines.append(f"{i}. " + " | ".join(parts))
        return "\n".join(lines)
    
    # Pattern 5: Large result set - summarize
    return f"📊 Βρέθηκαν {len(records)} εγγραφές. Δείχνω τις πρώτες 20:\n" + \
           format_result(records[:20])

# =============================================================================
# GRAPH EXTRACTION (for Cytoscape visualization)
# =============================================================================
def extract_graph_elements(records: List[Dict]) -> List[Dict]:
    """
    Extract nodes and edges from query results for Cytoscape visualization.
    """
    elements = []
    seen_nodes = set()
    
    for record in records:
        for key, value in record.items():
            # Handle nodes
            if hasattr(value, 'labels') and hasattr(value, 'element_id'):
                node_id = value.element_id
                if node_id not in seen_nodes:
                    seen_nodes.add(node_id)
                    label = next(iter(value.labels), "Node")
                    name = dict(value).get('name', dict(value).get('description', str(node_id)))
                    elements.append({
                        "data": {
                            "id": node_id,
                            "label": f"{label}: {name}"[:50]
                        }
                    })
            
            # Handle relationships
            if hasattr(value, 'type') and hasattr(value, 'start_node'):
                start_id = value.start_node.element_id
                end_id = value.end_node.element_id
                elements.append({
                    "data": {
                        "source": start_id,
                        "target": end_id,
                        "label": value.type
                    }
                })
    
    return elements

# =============================================================================
# BATCH EXECUTION
# =============================================================================
def run_queries_batch(
    authority: str, 
    year: str, 
    query_ids: List[int]
) -> Dict[int, List[Dict]]:
    """
    Run multiple predefined queries for a specific authority and year.
    Returns dict mapping query_id to results.
    """
    results = {}
    
    for qid in query_ids:
        query_def = get_predefined_query(qid)
        if not query_def:
            continue
        
        cypher = query_def["cypher"]
        # Replace placeholders
        cypher = cypher.replace("$name", f'"{authority}"')
        cypher = cypher.replace("$year", f'"{year}"')
        
        raw_results = execute_cypher(cypher, format_output=False)
        if isinstance(raw_results, list):
            results[qid] = raw_results
        else:
            results[qid] = []
    
    return results

# =============================================================================
# STATISTICS
# =============================================================================
def get_authority_statistics(authority: str, year: str) -> Dict:
    """Get basic statistics for an authority."""
    stats = {}
    
    # Total contracts
    query = '''
    MATCH (a:Authority {name: $name})-[:AWARDS]->(c:Contract)
    WHERE c.signed_date CONTAINS $year
    RETURN count(c) as total, sum(c.initial_value) as total_value
    '''
    result = execute_cypher(query, {"name": authority, "year": year}, format_output=False)
    if result and isinstance(result, list) and result:
        stats["total_contracts"] = result[0].get("total", 0)
        stats["total_value"] = result[0].get("total_value", 0)
    
    return stats
