"""
Simple3 - Entity Extractor
Αναγνώριση entities (Authority, ProcedureType, Year) από φυσική γλώσσα.
"""

import json
import re
import unicodedata
from difflib import SequenceMatcher
from typing import Any, Dict, List, Optional, Set

from config import BASE_DIR, STOPWORDS, ENTITY_MIN_SCORE, PROCEDURE_ALIASES

# =============================================================================
# ENTITY CACHE
# =============================================================================
_entity_cache = None

def load_entity_cache() -> Dict[str, List[str]]:
    """Load entity cache from JSON file."""
    global _entity_cache
    if _entity_cache is None:
        cache_path = BASE_DIR / "entity_cache.json"
        if cache_path.exists():
            with open(cache_path, encoding="utf-8") as f:
                _entity_cache = json.load(f)
        else:
            _entity_cache = {}
    return _entity_cache

def get_entity_values(property_key: str) -> List[str]:
    """Get all values for a specific entity property."""
    cache = load_entity_cache()
    return cache.get(property_key, [])

# =============================================================================
# TEXT NORMALIZATION
# =============================================================================
def normalize_text(text: str) -> str:
    """
    Normalize text for comparison:
    - Lowercase
    - Remove accents
    - Remove special characters
    - Strip whitespace
    """
    text = text.lower()
    text = unicodedata.normalize("NFD", text)
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    text = re.sub(r"[^\w\s]", "", text)
    return text.strip()

def light_normalize(text: str) -> str:
    """Light normalization - only lowercase and remove accents."""
    text = text.lower()
    text = unicodedata.normalize("NFD", text)
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    return text

# =============================================================================
# GARBAGE DETECTION
# =============================================================================
def _is_garbage_value(value: str) -> bool:
    """
    Detect garbage/invalid entity values.
    Filters out:
    - Very short values (<3 chars)
    - Values with gibberish patterns
    - Values that are just numbers
    """
    if len(value) < 3:
        return True
    
    # Just numbers
    if value.replace(" ", "").isdigit():
        return True
    
    # Gibberish pattern: too many consonants in a row
    consonant_pattern = r'[βγδζθκλμνξπρστφχψ]{5,}'
    if re.search(consonant_pattern, value.lower()):
        return True
    
    # Common garbage patterns
    garbage_patterns = ["ηφξ", "ξηγ", "χψω"]
    value_lower = value.lower()
    if any(pattern in value_lower for pattern in garbage_patterns):
        return True
    
    return False

# =============================================================================
# ENTITY EXTRACTION
# =============================================================================
def extract_entity_from_question(
    text: str,
    cache: Optional[Dict] = None,
    min_score: float = None,
    entity_types: Optional[List[str]] = None
) -> Optional[Dict[str, str]]:
    """
    Extract entity from question text using fuzzy matching.
    
    Args:
        text: Question text
        cache: Entity cache (loads default if None)
        min_score: Minimum match score (uses config default if None)
        entity_types: List of entity types to search (e.g., ["Authority"])
    
    Returns:
        Dict with keys: label, property, value (or None if no match)
    """
    if cache is None:
        cache = load_entity_cache()
    
    if min_score is None:
        min_score = ENTITY_MIN_SCORE
    
    if entity_types is None:
        entity_types = ["Authority"]  # Default to Authority only
    
    norm_text_light = light_normalize(text)
    norm_text = normalize_text(text)
    tokens = [t for t in norm_text.split() if t not in STOPWORDS and len(t) > 2]
    
    print(f"   🔎 Searching for entity in: '{text}'")
    print(f"   🔎 Tokens: {tokens}")
    
    # Collect all matches with scores
    matches = []
    
    for label_property, values in cache.items():
        if "." not in label_property:
            continue
        
        label, prop = label_property.split(".", 1)
        
        # Filter by entity type
        if label not in entity_types:
            continue
        
        for original in values:
            # Skip garbage values
            if _is_garbage_value(original):
                continue
            
            norm_val_light = light_normalize(original)
            norm_val = normalize_text(original)
            val_tokens = set(norm_val.split())
            
            # Score based on token matches
            score = 0.0
            matched_tokens = []
            
            for token in tokens:
                if len(token) >= 4:
                    # Exact token match (highest priority)
                    if token in val_tokens:
                        score += 10.0
                        matched_tokens.append(token)
                    # Token is substring of entity
                    elif token in norm_val:
                        score += 5.0
                        matched_tokens.append(token)
            
            if score > 0:
                # Prefer shorter entity names (more specific matches)
                length_penalty = len(original) / 100.0
                final_score = score - length_penalty
                matches.append({
                    "label": label,
                    "property": prop,
                    "value": original,
                    "score": final_score,
                    "matched_tokens": matched_tokens
                })
    
    if matches:
        # Sort by score descending
        matches.sort(key=lambda x: x["score"], reverse=True)
        best = matches[0]
        print(f"   ✅ Best match (score {best['score']:.1f}): '{best['value']}'")
        print(f"      Matched tokens: {best['matched_tokens']}")
        return {"label": best["label"], "property": best["property"], "value": best["value"]}
    
    # Fallback: fuzzy matching
    best_match = None
    best_score = 0.0
    
    for label_property, values in cache.items():
        if "." not in label_property:
            continue
        
        label, prop = label_property.split(".", 1)
        if label not in entity_types:
            continue
        
        for original in values:
            if _is_garbage_value(original):
                continue
            
            norm_val = normalize_text(original)
            fuzzy_score = SequenceMatcher(None, norm_text, norm_val).ratio()
            
            if fuzzy_score > best_score:
                best_score = fuzzy_score
                best_match = {"label": label, "property": prop, "value": original}
    
    if best_match and best_score >= min_score:
        print(f"   ✅ Fuzzy match (score {best_score:.2f}): '{best_match['value']}'")
        return best_match
    
    print(f"   ❌ No entity match found")
    return None

# =============================================================================
# YEAR EXTRACTION
# =============================================================================
def extract_year_from_question(question: str, default: str = "2024") -> str:
    """Extract year from question text."""
    # Pattern: 4-digit year between 2015-2030
    match = re.search(r'\b(20[1-3][0-9])\b', question)
    if match:
        return match.group(1)
    return default

# =============================================================================
# PROCEDURE TYPE DETECTION
# =============================================================================
def detect_procedure_type(
    text: str, 
    aliases: Optional[Dict[str, List[str]]] = None
) -> Optional[str]:
    """
    Detect procedure type from text.
    
    Returns the canonical procedure name or None.
    """
    if aliases is None:
        aliases = PROCEDURE_ALIASES
    
    norm_text = normalize_text(text)
    
    for canonical, alias_list in aliases.items():
        # Check canonical name
        if normalize_text(canonical) in norm_text:
            return canonical
        
        # Check aliases
        for alias in alias_list:
            if normalize_text(alias) in norm_text:
                return canonical
    
    return None

# =============================================================================
# COMPOUND EXTRACTION
# =============================================================================
def extract_all_entities(question: str) -> Dict[str, Any]:
    """
    Extract all relevant entities from a question.
    
    Returns dict with:
    - authority: Authority entity or None
    - year: Extracted year
    - procedure_type: Procedure type or None
    """
    cache = load_entity_cache()
    
    return {
        "authority": extract_entity_from_question(question, cache, entity_types=["Authority"]),
        "year": extract_year_from_question(question),
        "procedure_type": detect_procedure_type(question)
    }
