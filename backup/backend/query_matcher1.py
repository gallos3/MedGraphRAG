"""
Simple3 - Query Matcher
Semantic matching of natural language questions to predefined Cypher queries.
"""

import re
from difflib import SequenceMatcher
from typing import Dict, List, Optional, Tuple

from config import SIMILARITY_THRESHOLD, EMBEDDINGS_PATH

# =============================================================================
# EMBEDDER (Lazy Loading)
# =============================================================================
_embedder = None
_query_embeddings = None

def get_embedder():
    """Lazy load the sentence transformer model."""
    global _embedder
    if _embedder is None:
        try:
            from sentence_transformers import SentenceTransformer
            _embedder = SentenceTransformer(str(EMBEDDINGS_PATH))
        except Exception as e:
            print(f"⚠️ Could not load embedder: {e}")
            _embedder = False  # Mark as failed
    return _embedder if _embedder else None

def _compute_query_embeddings(queries):
    global _query_embeddings
    if _query_embeddings is not None:
        return _query_embeddings

    embedder = get_embedder()
    if not embedder:
        return {}

    _query_embeddings = {}
    texts = []
    qids = []

    for q in queries:
        aliases = q.get("on", [])
        if aliases:
            text = "; ".join(aliases)        # ✅ ALL aliases included
        else:
            text = q.get("description", "")

        texts.append(text)
        qids.append(str(q["id"]))

    if texts:
        embeddings = embedder.encode(texts, convert_to_tensor=True)
        for qid, emb in zip(qids, embeddings):
            _query_embeddings[qid] = emb

    return _query_embeddings

# =============================================================================
# SEMANTIC MATCHING
# =============================================================================
def get_query_match(
    question: str,
    queries: List[Dict],
    has_entity: bool = False,
    threshold: float = None
) -> Optional[Tuple[Dict, float]]:
    """
    Find the best matching predefined query using semantic similarity.
    
    Args:
        question: User's natural language question
        queries: List of predefined query dictionaries
        has_entity: Whether an entity was extracted (affects scoring)
        threshold: Minimum similarity score (uses config default if None)
    
    Returns:
        Tuple of (matched_query, score) or None if no match above threshold
    """
    if threshold is None:
        threshold = SIMILARITY_THRESHOLD
    
    embedder = get_embedder()
    
    # If no embedder, fall back to sequence matching
    if not embedder:
        return find_best_match_sequence(question, queries, threshold)
    
    # Compute embeddings
    query_embeddings = _compute_query_embeddings(queries)
    if not query_embeddings:
        return find_best_match_sequence(question, queries, threshold)
    
    # Encode the question
    try:
        import torch
        question_embedding = embedder.encode(question, convert_to_tensor=True)
    except Exception as e:
        print(f"⚠️ Encoding failed: {e}")
        return find_best_match_sequence(question, queries, threshold)
    
    # Find best match
    best_query = None
    best_score = 0.0
    
    from torch.nn.functional import cosine_similarity
    
    for q in queries:
        qid = str(q["id"])
        if qid not in query_embeddings:
            continue
        
        query_emb = query_embeddings[qid]
        similarity = cosine_similarity(
            question_embedding.unsqueeze(0),
            query_emb.unsqueeze(0)
        ).item()
        
        # Boost score if query expects entity and we have one
        if has_entity and "$name" in q.get("cypher", ""):
            similarity += 0.1
        
        if similarity > best_score:
            best_score = similarity
            best_query = q
    
    if best_query and best_score >= threshold:
        return (best_query, best_score)
    
    return None

# =============================================================================
# FALLBACK: SEQUENCE MATCHING
# =============================================================================
def find_best_match_sequence(question, queries, threshold):
    ql = question.lower()
    best_query = None
    best_score = 0.0

    for q in queries:
        candidates = q.get("on", [])
        if not candidates:
            candidates = [q.get("description", "")]

        for cand in candidates:
            score = SequenceMatcher(None, ql, cand.lower()).ratio()
            if score > best_score:
                best_score = score
                best_query = q

    if best_query and best_score >= threshold:
        return (best_query, best_score)

    return None

# =============================================================================
# SPECIAL QUERY DETECTION
# =============================================================================
def is_follow_up_question(question: str) -> bool:
    """
    Detect if question is a follow-up (asking for details about previous results).
    """
    follow_up_patterns = [
        r"^ποι[εέ][ςσ]",           # ποιες, ποιές
        r"^ποιο[ιί]",              # ποιοι, ποιοί
        r"^ονομαστικ[άα]",         # ονομαστικά
        r"^αναλυτικ[άα]",          # αναλυτικά
        r"^π[εέ]ς μου",            # πες μου
        r"^δ[εέ]ιξε",              # δείξε
        r"^ποι[αά] ε[ίι]ναι",      # ποια είναι
    ]
    
    question_lower = question.lower().strip()
    return any(re.match(pattern, question_lower) for pattern in follow_up_patterns)

def detect_output_type(question: str) -> str:
    """
    Detect desired output type from question.
    
    Returns: "graph", "chart", "report", or "text"
    """
    question_lower = question.lower()
    
    # Graph keywords
    if any(kw in question_lower for kw in ["γράφο", "γραφο", "graph", "δίκτυο", "network"]):
        return "graph"
    
    # Chart keywords
    if any(kw in question_lower for kw in ["διάγραμμα", "διαγραμμα", "chart", "γράφημα", "bar"]):
        return "chart"
    
    # Report keywords
    if any(kw in question_lower for kw in ["έκθεση", "εκθεση", "αναφορά", "αναφορα", "report", "docx"]):
        return "report"
    
    return "text"

def detect_normalized_query_type(question: str) -> Optional[str]:
    """
    Detect if asking for normalized/statistical analysis.
    
    Returns: "robust", "stdev", or None
    """
    question_lower = question.lower()
    
    if any(kw in question_lower for kw in ["robust", "ανθεκτική", "ανθεκτικη"]):
        return "robust"
    
    if any(kw in question_lower for kw in ["stdev", "std", "τυπική απόκλιση", "τυπικη αποκλιση"]):
        return "stdev"
    
    return None
