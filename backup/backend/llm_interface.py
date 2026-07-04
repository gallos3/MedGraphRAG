"""
Simple3 - LLM Interface (STREAMING VERSION)

Supports:
- Streaming responses (token by token)
- Optimized prompts
- llama-cpp-python streaming API
"""

from typing import Optional, Any, Generator
from config import MODEL_PATH


# =============================================================================
# TEXT POST-PROCESSING
# =============================================================================
def ensure_complete_text(text: str) -> str:
    """Return text trimmed to an (approximately) complete sentence.

    - If it already ends with . ! ; ? we leave it.
    - Otherwise we cut back to the last sentence terminator if it is not too early.
    - As a last resort we strip trailing punctuation/whitespace and add a period.
    """
    if not text:
        return text
    t = text.strip()
    if t.endswith(('.', '!', ';', '?')):
        return t

    last_period = t.rfind('.')
    last_question = t.rfind(';')
    last_exclaim = t.rfind('!')

    cut = max(last_period, last_question, last_exclaim)
    if cut > len(t) * 0.3:
        return t[:cut + 1]

    return t.rstrip(',;:- \t\n') + '.'


# =============================================================================
# LLM SINGLETON
# =============================================================================
_llm = None

def get_llm():
    """Lazy load LLM (non-streaming)."""
    global _llm
    if _llm is None:
        try:
            from llama_cpp import Llama
            _llm = Llama(
                model_path=str(MODEL_PATH),
                n_ctx=2048,
                n_threads=8,
                verbose=False
            )
        except Exception as e:
            print(f"Error loading Llama model: {e}")
            _llm = None
    return _llm


# =============================================================================
# GENERIC STREAMING WRAPPER
# =============================================================================
def stream_completion(
    prompt: str,
    max_tokens: int = 120,
    temperature: float = 0.1,
    stop: Optional[list] = None
) -> Generator[str, None, None]:
    """
    Wrapper for Llama streaming.

    Example:
        for token in stream_completion(prompt):
            print(token, end='', flush=True)
    """
    llm = get_llm()
    if not llm:
        yield "LLM not available"
        return
    
    stop = stop or ["\n\n"]
    
    try:
        for chunk in llm(
            prompt,
            max_tokens=max_tokens,
            temperature=temperature,
            stop=stop,
            stream=True
        ):
            token = chunk["choices"][0]["text"]
            if token:
                yield token
    except Exception as e:
        print(f"Streaming error: {e}")
        yield f"[Error: {e}]"


# =============================================================================
# SCHEMA (for Cypher generation)
# =============================================================================
SCHEMA_DESCRIPTION = """
Nodes:
- Authority (name): Αναθέτουσα αρχή
- Company (name): Εταιρεία/Ανάδοχος  
- Contract (id, title, initial_value, final_value, signed_date): Σύμβαση
- ProcedureType (description): Τύπος διαδικασίας
- CPV (code, description): Κωδικός CPV
- NUTS (code, description): Γεωγραφική περιοχή

Relationships:
- (Authority)-[:AWARDED]->(Contract)
- (Company)-[:WON]->(Contract)
- (Contract)-[:OF_TYPE]->(ProcedureType)
- (Contract)-[:HAS_CPV]->(CPV)
- (Contract)-[:IN_REGION]->(NUTS)

Rules:
- Χρησιμοποίησε aggregation (SUM, COUNT) όταν ρωτάνε για "πόσες", "συνολική αξία" κλπ.
- Φιλτράρισε με signed_date για χρονικά διαστήματα.
"""


# =============================================================================
# CYPHER GENERATION (non-streaming)
# =============================================================================
def generate_cypher_query(question: str) -> Optional[str]:
    """Generate Cypher query using LLM."""
    llm = get_llm()
    if not llm:
        return None
    
    # COMPACT PROMPT
    prompt = f"""Neo4j expert. Generate Cypher only.

Schema: {SCHEMA_DESCRIPTION}

Question: {question}

Cypher:"""
    
    try:
        response = llm(
            prompt,
            max_tokens=150,
            temperature=0.1,
            stop=["```", "\n\n", "Question:"]
        )
        
        generated = response["choices"][0]["text"].strip()
        generated = generated.replace("```cypher", "").replace("```", "").strip()
        return generated
    except Exception as e:
        print(f"Error generating Cypher: {e}")
        return None


def generate_cypher_query_stream(question: str) -> Generator[str, None, None]:
    """Streaming version for Cypher generation."""
    llm = get_llm()
    if not llm:
        yield "LLM not available"
        return
    
    prompt = f"""Neo4j expert. Generate Cypher only.

Schema: {SCHEMA_DESCRIPTION}

Question: {question}

Cypher:"""
    
    try:
        for chunk in llm(
            prompt,
            max_tokens=150,
            temperature=0.1,
            stop=["```", "\n\n", "Question:"],
            stream=True
        ):
            token = chunk["choices"][0]["text"]
            if token:
                yield token
    except Exception as e:
        yield f"[Error: {e}]"
from typing import Optional


# =============================================================================
# PREDEFINED FOLLOW-UPS (Γρήγορα, χωρίς LLM)
# =============================================================================
PREDEFINED_FOLLOWUPS = {
    # pattern → (προτροπή για τον χρήστη, ερώτηση για εκτέλεση)
    "απευθείας αναθέσεις": (
        "Θέλεις να δεις τους top 5 αναδόχους σε απευθείας αναθέσεις",
        "δείξε μου τους top 5 αναδόχους σε απευθείας αναθέσεις"
    ),
    "πόσες συμβάσεις": (
        "Θέλεις να δεις την κατανομή ανά τύπο διαδικασίας",
        "δείξε μου την κατανομή συμβάσεων ανά διαδικασία"
    ),
    "συνολική αξία": (
        "Θέλεις να δεις τη μέση αξία ανά σύμβαση",
        "ποια είναι η μέση αξία των συμβάσεων"
    ),
    "εταιρείες": (
        "Θέλεις να δεις τις top 10 εταιρείες",
        "δείξε μου τις top 10 εταιρείες"
    ),
    "αναθέτουσες αρχές": (
        "Θέλεις να δεις τις top 5 σε απευθείας αναθέσεις",
        "δείξε μου τις top 5 αναθέτουσες αρχές σε απευθείας αναθέσεις"
    ),
    "πλήθος": (
        "Θέλεις να δεις αναλυτικά τα αποτελέσματα",
        "δείξε μου αναλυτικά τα αποτελέσματα"
    ),
}

def generate_followup_question(user_question: str, base_answer: str, intent: str) -> Optional[str]:
    """
    Δημιουργεί πρόταση για επόμενη ερώτηση.
    
    ΣΕΙΡΑ:
    1. Πρώτα δοκιμάζει predefined patterns (instant)
    2. Μετά LLM αν διαθέσιμο
    
    Returns:
        str: Η προτεινόμενη ερώτηση, ή None
    """
    print(f"\n[FOLLOWUP] Generating follow-up for question: {user_question[:50]}...")
    
    # 1) Δοκίμασε predefined (instant)
    q_lower = user_question.lower()
    for pattern, (prompt_text, query_text) in PREDEFINED_FOLLOWUPS.items():
        if pattern in q_lower:
            print(f"[FOLLOWUP] ✅ Matched predefined pattern: '{pattern}'")
            return query_text
    
    print(f"[FOLLOWUP] No predefined match, trying LLM...")
    
    # 2) Δοκίμασε LLM
    try:
        from llm_interface import get_llm
        llm = get_llm()
        
        if not llm:
            print(f"[FOLLOWUP] LLM not available")
            return None

        # Κράτα μικρό context
        uq = user_question.strip()[:200]
        ans = base_answer.strip()[:400]

        prompt = f"""Είσαι σύμβουλος δημοσίων συμβάσεων.

Ο χρήστης ρώτησε: "{uq}"
Απάντηση: "{ans}"

Πρότεινε ΜΙΑ επόμενη ερώτηση για περαιτέρω ανάλυση δεδομένων (συμβάσεις, αναθέσεις, CPV, ανάδοχοι, ποσά).

Αν δεν υπάρχει φυσική συνέχεια, γράψε: ΚΑΜΙΑ

Ερώτηση:"""

        resp = llm(
            prompt,
            max_tokens=64,
            temperature=0.3,
            stop=["\n", "?"]
        )
        
        text = resp["choices"][0]["text"].strip()
        print(f"[FOLLOWUP] LLM response: '{text}'")
        
        # Καθάρισε
        text = text.lstrip("-•1234567890.) ")
        
        if not text or text.upper() in ["ΚΑΜΙΑ", "ΚΑΜΊΑ", "NONE", "-"]:
            print(f"[FOLLOWUP] LLM said no follow-up needed")
            return None
        
        # Πρόσθεσε ερωτηματικό αν λείπει
        if not text.endswith("?") and not text.endswith(";"):
            text = text + ";"
        
        print(f"[FOLLOWUP] ✅ Generated: '{text}'")
        return text
        
    except Exception as e:
        print(f"[FOLLOWUP] Error: {e}")
        return None


# =============================================================================
# ALTERNATIVE: Χρήση ΜΟΝΟ predefined (χωρίς LLM - πολύ γρήγορο)
# =============================================================================
def generate_followup_question_fast(user_question: str, base_answer: str, intent: str) -> Optional[str]:
    """
    Γρήγορη έκδοση χωρίς LLM.
    Χρησιμοποίησε αυτή αν το LLM είναι αργό.
    """
    q_lower = user_question.lower()
    
    for pattern, (prompt_text, query_text) in PREDEFINED_FOLLOWUPS.items():
        if pattern in q_lower:
            return query_text
    
    return None

# =============================================================================
# GENERAL QA (fallback)
# =============================================================================
def answer_general_question(question: str) -> str:
    """Fallback για γενικές ερωτήσεις."""
    llm = get_llm()
    if not llm:
        return "Το LLM δεν είναι διαθέσιμο."

    prompt = f"""Είσαι τεχνικός βοηθός για το εργαλείο Simple3 (δημόσιες συμβάσεις / διαγωνισμοί).
Κανόνες:
- Απάντα μόνο σε σωστά, φυσικά ελληνικά (1–3 σύντομες προτάσεις).
- Αν η ερώτηση χρειάζεται συγκεκριμένα δεδομένα από τη βάση (φορέας, έτος), πες ξεκάθαρα ότι ο χρήστης πρέπει να ρωτήσει με πλήρη επωνυμία και έτος — μην επινοείς νούμερα ή οντότητες.
- Μην επαναλαμβάνεις την ίδια ιδέα δύο φορές. Μην κόβεις τη φράση στη μέση χωρίς νόημα.

Ερώτηση: {question}

Απάντηση:"""

    try:
        response = llm(
            prompt,
            max_tokens=120,
            temperature=0.15,
            stop=["\n\n", "Ερώτηση:"]
        )
        text = response["choices"][0]["text"].strip()
        text = ensure_complete_text(text)
        return text
    except Exception as e:
        return f"Σφάλμα: {e}"


def answer_general_question_stream(question: str) -> Generator[str, None, None]:
    """Streaming version."""
    llm = get_llm()
    if not llm:
        yield "Το LLM δεν είναι διαθέσιμο."
        return

    prompt = f"""Είσαι τεχνικός βοηθός για το εργαλείο Simple3 (δημόσιες συμβάσεις).
Απάντηση σε σωστά ελληνικά, 1–3 σύντομες προτάσεις. Αν λείπουν στοιχεία (φορέας, έτος), πες να διευκρινίσει — μην επινοείς.

Ερώτηση: {question}

Απάντηση:"""

    try:
        for chunk in llm(
            prompt,
            max_tokens=120,
            temperature=0.15,
            stop=["\n\n", "Ερώτηση:"],
            stream=True
        ):
            token = chunk["choices"][0]["text"]
            if token:
                yield token
    except Exception as e:
        yield f"Σφάλμα: {e}"


# =============================================================================
# LEGAL ANSWER WITH RAG (compact)
# =============================================================================
def generate_legal_answer(question: str, passages: list) -> str:
    """Legal answer με RAG context."""
    llm = get_llm()
    if not llm:
        return "LLM δεν είναι διαθέσιμο."

    context = passages[0][:400] if passages else "(κανένα)"

    prompt = f"""Νομικός σύμβουλος. Απάντησε σε 2 προτάσεις.

Ερώτηση: {question}
Νόμος: {context}

Απάντηση:"""

    try:
        resp = llm(prompt, max_tokens=100, temperature=0.1)
        text = resp["choices"][0]["text"].strip()
        text = ensure_complete_text(text)
        return text
    except:
        return "Σφάλμα επεξεργασίας."


def generate_legal_answer_stream(question: str, passages: list) -> Generator[str, None, None]:
    """Streaming legal answer."""
    llm = get_llm()
    if not llm:
        yield "LLM δεν είναι διαθέσιμο."
        return

    context = passages[0][:400] if passages else "(κανένα)"

    prompt = f"""Νομικός σύμβουλος. Απάντησε σε 2 προτάσεις.

Ερώτηση: {question}
Νόμος: {context}

Απάντηση:"""

    try:
        for chunk in llm(
            prompt,
            max_tokens=100,
            temperature=0.1,
            stop=["\n\n", "Ερώτηση:"],
            stream=True
        ):
            token = chunk["choices"][0]["text"]
            if token:
                yield token
    except Exception as e:
        yield f"Σφάλμα: {e}"


# =============================================================================
# SUMMARY (compact)
# =============================================================================
def summarize_query_result(question: str, results: Any) -> str:
    """Summarize Neo4j results."""
    if isinstance(results, str):
        return results
    if not results:
        return "Δεν βρέθηκαν αποτελέσματα."
    
    llm = get_llm()
    if not llm:
        # Simple fallback
        if len(results) == 1 and len(results[0]) == 1:
            return str(list(results[0].values())[0])
        return str(results[:3])

    import json
    data = json.dumps(results[:5], ensure_ascii=False)

    prompt = f"""Απάντησε στα ελληνικά σε 1-2 προτάσεις.

Ερώτηση: {question}
Δεδομένα: {data[:300]}

Απάντηση:"""

    try:
        resp = llm(prompt, max_tokens=80, temperature=0.1)
        text = resp["choices"][0]["text"].strip()
        text = ensure_complete_text(text)
        return text
    except:
        return str(results[:3])
