# =====================================================================
# Simple3 - LLM Interface
# Backend: llama-cpp-python
# Model: Qwen2.5-3B-Instruct Q4_K_M
# =====================================================================

import json
from typing import Optional, Generator, Any
from llama_cpp import Llama

from config import MODEL_PATH

# -----------------------------------------------------------
# MODEL INIT
# -----------------------------------------------------------

llm = Llama(
    model_path=MODEL_PATH,
    n_ctx=4096,
    n_threads=6,      # Ryzen 5700U - 8 threads, κράτα 6 για το σύστημα
    n_gpu_layers=0,   # Integrated GPU - όλα στη CPU
    verbose=False
)

# -----------------------------------------------------------
# HYBRID STRICT SYSTEM PROMPT
# -----------------------------------------------------------
HYBRID_SYSTEM_PROMPT = (
    "You are an expert medical assistant. "
    "When context is provided, use it as your primary source. "
    "When context is missing or doesn't cover the topic, use your general medical knowledge to give a complete, accurate answer. "
    "Never refuse to answer a medical question solely because it wasn't in the provided snippets. "
    "Respond in English."
)

STOP_SEQUENCES = ["###", "Ερώτηση:", "ΑΠΑΝΤΗΣΗ:", "<|im_end|>"]

# -----------------------------------------------------------
# ΒΟΗΘΗΤΙΚΗ ΣΥΝΑΡΤΗΣΗ ΓΙΑ ΠΛΗΡΗ ΠΡΟΤΑΣΗ
# -----------------------------------------------------------
def ensure_sentence(t: str) -> str:
    if not t:
        return t
    t = t.strip()
    if t.endswith(('.', ';', '?', '!')):
        return t
    return t + '.'

# -----------------------------------------------------------
# ΒΑΣΙΚΗ ΚΛΗΣΗ LLM
# -----------------------------------------------------------
def call_llm(prompt: str, max_tokens: int = 256, temperature: float = 0.0, system_prompt: str = None) -> str:
    try:
        sys_p = system_prompt if system_prompt else HYBRID_SYSTEM_PROMPT
        full_prompt = f"<|im_start|>system\n{sys_p}<|im_end|>\n<|im_start|>user\n{prompt}<|im_end|>\n<|im_start|>assistant\n"
        resp = llm(
            full_prompt,
            max_tokens=max_tokens,
            temperature=temperature,
            stop=STOP_SEQUENCES,
        )
        text = resp["choices"][0]["text"].strip()
        return ensure_sentence(text)
    except Exception as e:
        return f"[LLM Error: {e}]"

def call_llm_json(prompt: str, max_tokens: int = 512, temperature: float = 0.0, system_prompt: str = None, retries: int = 3) -> str:
    """Same as call_llm but enforces JSON structure with retries."""
    import json
    
    sys_p = system_prompt if system_prompt else HYBRID_SYSTEM_PROMPT
    sys_p += "\nIMPORTANT: You must return valid JSON only. No markdown formatting, no explanations."
    
    for attempt in range(retries):
        try:
            full_prompt = f"<|im_start|>system\n{sys_p}<|im_end|>\n<|im_start|>user\n{prompt}<|im_end|>\n<|im_start|>assistant\n"
            resp = llm(
                full_prompt,
                max_tokens=max_tokens,
                temperature=temperature,
                stop=STOP_SEQUENCES,
            )
            text = resp["choices"][0]["text"].strip()
            
            # Attempt to parse to ensure it's valid JSON
            # Find the first { and last }
            if "{" in text and "}" in text:
                start = text.index("{")
                end = text.rindex("}") + 1
                json_str = text[start:end]
                json.loads(json_str)  # Will raise ValueError if invalid
                return json_str
            else:
                raise ValueError("No JSON object found in output.")
                
        except Exception as e:
            print(f"[LLM JSON Error - Attempt {attempt+1}/{retries}]: {e}")
            # If this is the last attempt, return a fallback empty JSON string
            if attempt == retries - 1:
                return "{}"

# -----------------------------------------------------------
# STREAMING
# -----------------------------------------------------------
def stream_llm(prompt: str, max_tokens: int = 256, temperature: float = 0.0, system_prompt: str = None) -> Generator:
    try:
        sys_p = system_prompt if system_prompt else HYBRID_SYSTEM_PROMPT
        full_prompt = f"<|im_start|>system\n{sys_p}<|im_end|>\n<|im_start|>user\n{prompt}<|im_end|>\n<|im_start|>assistant\n"
        stream = llm(
            full_prompt,
            max_tokens=max_tokens,
            temperature=temperature,
            stop=STOP_SEQUENCES,
            stream=True
        )
        for chunk in stream:
            token = chunk["choices"][0]["text"]
            if token:
                yield token
    except Exception as e:
        yield f"[Streaming Error: {e}]"

# -----------------------------------------------------------
# SCHEMA ΓΙΑ CYPHER
# -----------------------------------------------------------
SCHEMA = """
Nodes:
- Disease(name, description)
- Symptom(name)
- Exam(name, type)
- Drug(name, class)
- Specialty(name)
- PubMedArticle(pmid, title, year, abstract)

Rels:
- (Disease)-[:PRESENTS_WITH]->(Symptom)
- (Disease)-[:DIAGNOSED_BY]->(Exam)
- (Disease)-[:TREATED_BY]->(Drug)
- (Specialty)-[:TREATS]->(Disease)
- (PubMedArticle)-[:SUPPORTS]->(Disease)
- (PubMedArticle)-[:MENTIONS]->(Symptom)
"""

# -----------------------------------------------------------
# CYPHER GENERATION - ΔΕΝ ΧΡΗΣΙΜΟΠΟΙΕΙΤΑΙ (predefined queries)
# Διατηρείται μόνο για backwards compatibility με engine.py
# -----------------------------------------------------------
def generate_cypher_query(question: str) -> str:
    return ""   # Επιστρέφει κενό — το engine πέφτει στο fallback

# -----------------------------------------------------------
# LEGAL RAG RESPONSE
# -----------------------------------------------------------
def generate_legal_answer(question: str, passages: list) -> str:
    context = passages[0][:600] if passages else "(κανένα διαθέσιμο απόσπασμα)"
    prompt = f"""Απάντησε ΜΟΝΟ βάσει του αποσπάσματος. Όχι επινοήσεις νόμων ή άρθρων.

ΑΠΟΣΠΑΣΜΑ:
{context}

ΕΡΩΤΗΣΗ:
{question}"""
    return call_llm(prompt, 200)

# -----------------------------------------------------------
# SUMMARY
# -----------------------------------------------------------
def summarize_query_result(question: str, results: Any) -> str:
    if isinstance(results, str):
        return results
    if not results:
        return "Δεν βρέθηκαν αποτελέσματα."

    subset = json.dumps(results[:5], ensure_ascii=False)
    prompt = f"""Σύνθεση 1–2 προτάσεων, καθαρή και διοικητική.

Ερώτηση: {question}
Δεδομένα: {subset}"""
    return call_llm(prompt, 150)

# -----------------------------------------------------------
# GENERAL Q/A
# -----------------------------------------------------------
def answer_general_question(question: str) -> str:
    prompt = f"Ερώτηση: {question}\n\nΑπάντηση (χωρίς επινοήσεις):"
    return call_llm(prompt, 200)

def answer_general_question_stream(question: str) -> Generator:
    return stream_llm(f"Απάντησε χωρίς επινοήσεις:\n{question}", 200)

# -----------------------------------------------------------
# FOLLOW-UP SUGGESTION
# -----------------------------------------------------------
def generate_followup_question(user_q: str, base_answer: str, intent: str) -> Optional[str]:
    prompt = f"""Διατύπωσε ΜΙΑ σύντομη, λογική επόμενη ερώτηση, χωρίς επινοήσεις.

Ερώτηση χρήστη: {user_q}
Απάντηση: {base_answer}

Επόμενη ερώτηση:"""
    t = call_llm(prompt, 60)
    t = t.strip()
    return t if len(t) > 2 else None

# -----------------------------------------------------------
# BACKWARDS COMPATIBILITY
# -----------------------------------------------------------
def get_llm():
    """Backwards-compatible dummy για engine.py / agent_modules.py"""
    return llm