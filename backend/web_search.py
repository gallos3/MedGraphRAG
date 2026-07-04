"""
MedGraphRAG - Tavily Web Search Module
Fetches up-to-date web context for medical questions.
"""
from typing import List

try:
    from tavily import TavilyClient
    TAVILY_AVAILABLE = True
except ImportError:
    TAVILY_AVAILABLE = False

from config import TAVILY_API_KEY

_client = None

def _get_client() -> "TavilyClient":
    global _client
    if _client is None:
        if not TAVILY_AVAILABLE:
            raise RuntimeError("tavily-python is not installed. Run: pip install tavily-python")
        if not TAVILY_API_KEY:
            raise RuntimeError("TAVILY_API_KEY is not set in config.json or environment.")
        _client = TavilyClient(api_key=TAVILY_API_KEY)
    return _client


def mask_query(question: str) -> str:
    """Strips PHI-like or conversational text, returning only medical keywords."""
    import re
    
    # 1. Strip ages, numbers, BP formats, percentages
    text = re.sub(r'\d+-?y(?:ear)?s?-?o(?:ld)?', '', question, flags=re.IGNORECASE)  # e.g., 72yo, 72-year-old
    text = re.sub(r'\b\d{2,3}/\d{2,3}\b', '', text)  # BP e.g., 150/90
    text = re.sub(r'\d+%', '', text)  # e.g., 96%
    text = re.sub(r'\b\d+\b', '', text)  # all remaining standalone numbers
    
    # 2. Strip conversational/stop words
    stop_words = {"patient", "he", "she", "his", "her", "presenting", "with", "history", "blood", "pressure", "hr", "bp", "spo2", "rr", "temp", "give", "order", "i", "will", "what", "is", "the", "a", "an", "this", "that", "of", "and"}
    words = text.split()
    masked = [w for w in words if w.lower().strip("?,.:;()[]") not in stop_words and len(w) > 3]
    return " ".join(masked)

def search_web(question: str, max_results: int = 3) -> str:
    """
    Searches the web via Tavily and returns a compact context string.
    Returns empty string if Tavily is not configured or fails.

    Args:
        question:    The medical question to search for.
        max_results: Number of results to retrieve (default 3).

    Returns:
        A formatted string with web snippets, or "" on failure.
    """
    if not TAVILY_API_KEY:
        print("[web_search] ⚠️  TAVILY_API_KEY not set — skipping web search.")
        return ""

    masked_query = mask_query(question)
    if not masked_query:
        return ""
    
    print(f"[web_search] 🔒 Privacy Masking applied. Sending query: '{masked_query}'")

    try:
        client = _get_client()
        response = client.search(
            query=masked_query,
            search_depth="basic",       # "basic" is faster; use "advanced" for deeper results
            max_results=max_results,
            include_answer=True,        # Tavily returns a pre-synthesised answer too
            topic="general",
        )

        parts: List[str] = []

        # Tavily's own synthesised answer (very concise)
        if response.get("answer"):
            parts.append(f"Web summary: {response['answer']}")

        # Individual result snippets
        for r in response.get("results", [])[:max_results]:
            title   = r.get("title", "")
            content = r.get("content", "")[:300]   # keep short to save tokens
            url     = r.get("url", "")
            parts.append(f"[{title}] {content}  (source: {url})")

        if not parts:
            return ""

        return "\n".join(parts)

    except Exception as e:
        print(f"[web_search] ❌ Tavily error: {e}")
        return ""
