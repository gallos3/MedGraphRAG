"""
Simple3 - Main Engine
Orchestrates all components to answer natural language questions.
"""

import re
from typing import Any, Dict, List, Optional, Tuple, Union

from config import (
    SIMILARITY_THRESHOLD, is_dangerous_query,
    DirectAwardThresholds, EXCLUDED_CPV_CODES
)
from database import (
    execute_cypher, get_predefined_query, get_all_predefined_queries,
    replace_entity_in_query, extract_graph_elements
)
from entity_extractor import (
    extract_entity_from_question, extract_year_from_question,
    detect_procedure_type, load_entity_cache
)
from query_matcher import (
    get_query_match, is_follow_up_question, detect_output_type,
    detect_normalized_query_type
)
from llm_interface import generate_cypher
from report_generator import (
    generate_full_audit_report, generate_minimal_audit_report,
    run_illegal_award_checks_and_export_docx, get_latest_export_path
)

# =============================================================================
# STATE
# =============================================================================
_last_query_id = None
_last_entity = None
_last_results = None

# =============================================================================
# MAIN ENTRY POINT
# =============================================================================
def answer_question(
    question: str,
    previous_question: str = ""
) -> Union[str, Dict[str, Any]]:
    """
    Main entry point - answer a natural language question.
    
    Args:
        question: User's question
        previous_question: Previous question (for follow-ups)
    
    Returns:
        String response or dict with action/data for charts/graphs
    """
    global _last_query_id, _last_entity, _last_results
    
    print(f"\n{'='*60}")
    print(f"📝 ΕΡΩΤΗΣΗ: {question}")
    print(f"{'='*60}")
    
    # Safety check
    if is_dangerous_query(question):
        print("⛔ DANGEROUS QUERY - blocked")
        return "⚠️ Η εντολή σου θεωρήθηκε επικίνδυνη και δεν εκτελέστηκε."
    
    # Check for report requests
    if _is_report_request(question):
        print("📄 Detected: REPORT REQUEST")
        return _handle_report_request(question)
    
    # Check for illegal awards batch report
    if _is_illegal_awards_report_request(question):
        print("📄 Detected: ILLEGAL AWARDS REPORT REQUEST")
        return _handle_illegal_awards_report(question)
    
    # Check for follow-up question
    if is_follow_up_question(question) and _last_query_id:
        print(f"🔄 Detected: FOLLOW-UP (last query: {_last_query_id})")
        return _handle_follow_up(question)
    
    # Load entity cache and extract entities
    entity_cache = load_entity_cache()
    entity = extract_entity_from_question(question, entity_cache)
    year = extract_year_from_question(question)
    
    print(f"🔍 Entity extracted: {entity}")
    print(f"📅 Year extracted: {year}")
    
    # Get all predefined queries
    queries = get_all_predefined_queries()
    print(f"📚 Loaded {len(queries)} predefined queries")
    
    # Try semantic matching
    match_result = get_query_match(
        question, 
        queries, 
        has_entity=(entity is not None),
        threshold=SIMILARITY_THRESHOLD
    )
    
    if match_result:
        matched_query, score = match_result
        print(f"✅ MATCH FOUND!")
        print(f"   Query ID: {matched_query['id']}")
        print(f"   Score: {score:.3f}")
        print(f"   Description: {matched_query.get('description', 'N/A')}")
        print(f"   Cypher: {matched_query['cypher'][:100]}...")
        return _execute_matched_query(matched_query, entity, year, question)
    
    # No match - try LLM fallback
    print(f"❌ NO MATCH (threshold: {SIMILARITY_THRESHOLD})")
    print(f"🤖 Trying LLM fallback...")
    return _handle_no_match(question, entity, year)

# =============================================================================
# REQUEST TYPE DETECTION
# =============================================================================
def _is_report_request(question: str) -> bool:
    """Check if question is asking for an audit report."""
    q_lower = question.lower()
    report_keywords = ["έκθεση", "εκθεση", "αναφορά", "αναφορα", "report", "audit"]
    authority_keywords = ["για", "της", "του", "αρχή", "αρχης"]
    
    has_report = any(kw in q_lower for kw in report_keywords)
    has_authority = any(kw in q_lower for kw in authority_keywords)
    
    return has_report and has_authority

def _is_illegal_awards_report_request(question: str) -> bool:
    """Check if asking for batch illegal awards report."""
    q_lower = question.lower()
    patterns = [
        "συγκεντρωτική έκθεση",
        "συγκεντρωτικη εκθεση",
        "όλες τις παραβάσεις",
        "ολες τις παραβασεις",
        "παράνομες αναθέσεις",
        "παρανομες αναθεσεις",
        "υπερβάσεις ορίου",
        "υπερβασεις οριου"
    ]
    return any(p in q_lower for p in patterns)

# =============================================================================
# HANDLERS
# =============================================================================
def _handle_report_request(question: str) -> Dict[str, Any]:
    """Handle request for audit report."""
    entity_cache = load_entity_cache()
    entity = extract_entity_from_question(question, entity_cache)
    year = extract_year_from_question(question)
    
    if not entity:
        return {
            "text": "❓ Δεν κατάφερα να αναγνωρίσω την αναθέτουσα αρχή. Παρακαλώ διευκρίνισε."
        }
    
    authority = entity["value"]
    
    try:
        filepath = generate_full_audit_report(authority, year)
        return {
            "text": f"✅ Δημιουργήθηκε έκθεση ελέγχου για **{authority}** ({year}).\n\n📥 [Κατέβασε την έκθεση](/reports/{filepath.split('/')[-1]})",
            "action": "report_generated",
            "filepath": filepath
        }
    except Exception as e:
        return {
            "text": f"❌ Σφάλμα κατά τη δημιουργία της έκθεσης: {str(e)}"
        }

def _handle_illegal_awards_report(question: str) -> Dict[str, Any]:
    """Handle request for batch illegal awards report."""
    year = extract_year_from_question(question)
    
    try:
        filepath = run_illegal_award_checks_and_export_docx(year)
        return {
            "text": f"✅ Δημιουργήθηκε συγκεντρωτική έκθεση παραβάσεων για το {year}.\n\n📥 Χρησιμοποίησε το κουμπί 'Κατέβασε αναφορά' για να την αποθηκεύσεις.",
            "action": "report_generated",
            "filepath": filepath
        }
    except Exception as e:
        return {
            "text": f"❌ Σφάλμα: {str(e)}"
        }

def _handle_follow_up(question: str) -> Union[str, Dict[str, Any]]:
    """Handle follow-up questions using previous context."""
    global _last_query_id, _last_entity, _last_results
    
    # Try to get detailed version of last query
    detail_query_id = f"{_last_query_id}_detail"
    detail_query = get_predefined_query(detail_query_id)
    
    if detail_query and _last_entity:
        cypher = detail_query["cypher"]
        cypher = replace_entity_in_query(cypher, _last_entity["value"])
        result = execute_cypher(cypher)
        return result
    
    # Otherwise return last results
    if _last_results:
        return f"📋 Τα τελευταία αποτελέσματα:\n{_last_results}"
    
    return "❓ Δεν έχω προηγούμενο context. Παρακαλώ κάνε μια νέα ερώτηση."

def _execute_matched_query(
    query: Dict,
    entity: Optional[Dict],
    year: str,
    question: str
) -> Union[str, Dict[str, Any]]:
    """Execute a matched predefined query."""
    global _last_query_id, _last_entity, _last_results
    
    query_id = query["id"]
    cypher = query["cypher"]
    description = query.get("description", "")
    
    print(f"\n🚀 EXECUTING QUERY...")
    
    # Replace placeholders
    if entity and "$name" in cypher:
        cypher = replace_entity_in_query(cypher, entity["value"])
        _last_entity = entity
        print(f"   Replaced $name with: {entity['value']}")
    
    if "$year" in cypher:
        cypher = cypher.replace("$year", f'"{year}"')
        print(f"   Replaced $year with: {year}")
    
    _last_query_id = query_id
    
    print(f"   Final Cypher: {cypher}")
    
    # Detect output type
    output_type = detect_output_type(question)
    print(f"   Output type: {output_type}")
    
    # Execute query
    if output_type == "graph":
        raw_results = execute_cypher(cypher, format_output=False)
        if isinstance(raw_results, list):
            elements = extract_graph_elements(raw_results)
            print(f"   ✅ Graph result: {len(elements.get('nodes', []))} nodes, {len(elements.get('edges', []))} edges")
            return {
                "action": "show_graph",
                "data": elements,
                "text": f"🧠 {description}"
            }
    
    if output_type == "chart":
        raw_results = execute_cypher(cypher, format_output=False)
        if isinstance(raw_results, list):
            print(f"   ✅ Chart result: {len(raw_results)} data points")
            return {
                "action": "show_chart",
                "data": raw_results,
                "text": f"📊 {description}"
            }
    
    # Default: text result
    result = execute_cypher(cypher)
    _last_results = result
    
    print(f"   ✅ Text result: {result[:200]}..." if len(str(result)) > 200 else f"   ✅ Text result: {result}")
    
    return result

def _handle_no_match(
    question: str,
    entity: Optional[Dict],
    year: str
) -> str:
    """Handle case when no predefined query matches."""
    # Try LLM fallback
    print(f"🤖 Calling LLM to generate Cypher...")
    generated_cypher = generate_cypher(question)
    
    if generated_cypher:
        print(f"   LLM generated: {generated_cypher}")
        
        # Replace entity if found
        if entity and "$name" in generated_cypher:
            generated_cypher = replace_entity_in_query(generated_cypher, entity["value"])
            print(f"   After entity replacement: {generated_cypher}")
        
        result = execute_cypher(generated_cypher)
        
        if not result.startswith("❌"):
            print(f"   ✅ LLM query succeeded!")
            return f"🤖 (AI-generated query)\n\n{result}"
        else:
            print(f"   ❌ LLM query failed: {result}")
    else:
        print(f"   ❌ LLM returned no query")
    
    # Complete failure
    print(f"❌ COMPLETE FAILURE - showing suggestions")
    suggestions = [
        "• Πόσες συμβάσεις έχει η [αρχή];",
        "• Ποιες εταιρείες συνεργάζονται με [αρχή];",
        "• Δείξε μου απευθείας αναθέσεις πάνω από 30.000€",
        "• Φτιάξε έκθεση ελέγχου για [αρχή]"
    ]
    
    return (
        "❓ Δεν κατάφερα να κατανοήσω την ερώτησή σου.\n\n"
        "Δοκίμασε κάτι σαν:\n" + "\n".join(suggestions)
    )

# =============================================================================
# UTILITY FUNCTIONS (for backward compatibility)
# =============================================================================
def get_query_ranking(query_id: int, norm_type: str = "robust") -> str:
    """Get ranking results for a specific query type."""
    # Implementation depends on your ranking data structure
    return "Ranking functionality - to be implemented based on your data"

def get_normalized_results(norm_type: str = "robust") -> str:
    """Get normalized ranking results."""
    return "Normalized results - to be implemented based on your data"

# =============================================================================
# EXPORTS (for server.py compatibility)
# =============================================================================
__all__ = [
    'answer_question',
    'generate_full_audit_report',
    'generate_minimal_audit_report',
    'run_illegal_award_checks_and_export_docx',
    'get_latest_export_path',
    'get_query_ranking',
    'get_normalized_results'
]
