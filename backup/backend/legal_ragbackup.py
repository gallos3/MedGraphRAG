# legal_rag.py
"""
Simple3 - Legal RAG module

Υπεύθυνο για:
- φόρτωση νομικού corpus (Ν.4412/2016, Presetex, νομολογία κ.λπ.)
- δημιουργία embeddings
- αναζήτηση σχετικών αποσπασμάτων βάσει ερώτησης (RAG)

ΠΡΟΫΠΟΘΕΣΗ:
- Ένα αρχείο legal_corpus.jsonl στον ίδιο φάκελο, με γραμμές τύπου:
  {"id": "4412_32_2_g", "source": "Ν.4412/2016, άρθρο 32 παρ.2γ", "text": "Το πλήρες κείμενο..."}
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import List, Dict, Any, Optional

import numpy as np

try:
    import faiss  # προαιρετικό, για γρηγορότερο search
    FAISS_AVAILABLE = True
except ImportError:
    faiss = None
    FAISS_AVAILABLE = False

try:
    from sentence_transformers import SentenceTransformer
    ST_AVAILABLE = True
except ImportError:
    SentenceTransformer = None
    ST_AVAILABLE = False


# =============================================================================
# GLOBALS
# =============================================================================

BASE_DIR = Path(__file__).resolve().parent
CORPUS_PATH = BASE_DIR / "legal_corpus.jsonl"

_MODEL = None
_EMBEDDINGS = None          # np.ndarray [N, dim]
_INDEX = None               # FAISS index ή None
_LEGAL_DOCS: List[Dict[str, Any]] = []  # κάθε στοιχείο: {"id", "source", "text"}


# =============================================================================
# HELPERS
# =============================================================================

def _load_corpus(path: Path) -> List[Dict[str, Any]]:
    """
    Φορτώνει το corpus από legal_corpus.jsonl.
    Κάθε γραμμή πρέπει να είναι JSON με κλειδιά:
      - id: μοναδικό string
      - source: π.χ. "Ν.4412/2016, άρθρο 32 παρ.2γ"
      - text: το κείμενο του αποσπάσματος
    """
    if not path.exists():
        print(f"[legal_rag] ⚠️ Δεν βρέθηκε το corpus: {path}")
        return []

    docs: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                if "text" not in obj:
                    continue
                docs.append(obj)
            except json.JSONDecodeError:
                continue

    print(f"[legal_rag] Φορτώθηκαν {len(docs)} νομικά αποσπάσματα από {path.name}")
    return docs


def _get_model() -> Any:
    """
    Φορτώνει (μονό) το SentenceTransformer model.
    Μπορείς να αλλάξεις το path με local model που έχεις ήδη.
    """
    global _MODEL

    if _MODEL is not None:
        return _MODEL

    if not ST_AVAILABLE:
        raise RuntimeError(
            "[legal_rag] Δεν είναι εγκατεστημένο το sentence-transformers. "
            "Εγκατέστησέ το με: pip install sentence-transformers"
        )

    # Διάλεξε ένα multilingual model (καλό και για ελληνικά)
    model_name = os.environ.get(
        "LEGAL_RAG_MODEL",
        "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
    )
    print(f"[legal_rag] Φόρτωση embedding model: {model_name}")
    _MODEL = SentenceTransformer(model_name)
    return _MODEL


def _build_index():
    """
    Δημιουργεί embeddings & FAISS index (αν υπάρχει).
    Αν δεν υπάρχει FAISS, κρατάει μόνο το np.ndarray των embeddings
    και θα κάνουμε manual cosine similarity.
    """
    global _LEGAL_DOCS, _EMBEDDINGS, _INDEX

    if _EMBEDDINGS is not None:
        return

    _LEGAL_DOCS = _load_corpus(CORPUS_PATH)
    if not _LEGAL_DOCS:
        print("[legal_rag] ⚠️ Άδειο νομικό corpus.")
        _EMBEDDINGS = np.zeros((0, 384), dtype="float32")
        _INDEX = None
        return

    model = _get_model()
    texts = [doc["text"] for doc in _LEGAL_DOCS]
    print("[legal_rag] Υπολογισμός embeddings για νομικά αποσπάσματα...")
    emb = model.encode(texts, convert_to_numpy=True, show_progress_bar=False)
    _EMBEDDINGS = emb.astype("float32")

    if FAISS_AVAILABLE:
        dim = _EMBEDDINGS.shape[1]
        index = faiss.IndexFlatL2(dim)
        index.add(_EMBEDDINGS)
        _INDEX = index
        print(f"[legal_rag] FAISS index έτοιμο με {_EMBEDDINGS.shape[0]} vectors, dim={dim}")
    else:
        _INDEX = None
        print("[legal_rag] FAISS δεν είναι διαθέσιμο. Θα γίνει manual similarity search.")


def _ensure_ready():
    """Lazy init για corpus + embeddings + index."""
    if _EMBEDDINGS is None:
        _build_index()


def _cosine_sim(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Υπολογισμός cosine similarity μεταξύ ερωτήματος (1, dim) και corpus (N, dim)."""
    a_norm = a / (np.linalg.norm(a, axis=1, keepdims=True) + 1e-9)
    b_norm = b / (np.linalg.norm(b, axis=1, keepdims=True) + 1e-9)
    return np.dot(a_norm, b_norm.T)

import re

def _extract_law_number(text: str) -> Optional[str]:
    patterns = [
        r'ν\.?\s*(\d{4})',
        r'νόμο[ςυ]?\s*(\d{4})',
        r'Ν\.?\s*(\d{4})',
        r'\b(\d{4})/\d{2,4}\b',
    ]
    for pat in patterns:
        m = re.search(pat, text)
        if m:
            return m.group(1)
    return None

# =============================================================================
# PUBLIC API
# =============================================================================

def search_legal_corpus(question: str, k: int = 5) -> List[str]:
    """
    Δέχεται νομική ερώτηση (π.χ. 'τι λέει το 32.2γ για απρόβλεπτες περιστάσεις;')
    και επιστρέφει λίστα από τα k πιο σχετικά αποσπάσματα κειμένου.

    Αυτή τη συνάρτηση θα καλεί ο agent στο engine.py.
    """
    _ensure_ready()
    law_num = _extract_law_number(question)
    docs = _LEGAL_DOCS
    emb = _EMBEDDINGS

    if law_num:
        filtered_idx = [
            i for i, d in enumerate(docs)
            if str(law_num) in str(d.get("source", ""))
        ]
        if filtered_idx:
            docs = [docs[i] for i in filtered_idx]
            emb = emb[filtered_idx, :]

    if _EMBEDDINGS is None or _EMBEDDINGS.shape[0] == 0:
        print("[legal_rag] ⚠️ Δεν υπάρχουν διαθέσιμα νομικά αποσπάσματα για RAG.")
        return []

    model = _get_model()
    q_emb = model.encode([question], convert_to_numpy=True).astype("float32")

    if FAISS_AVAILABLE and _INDEX is not None:
        D, I = _INDEX.search(q_emb, min(k, _EMBEDDINGS.shape[0]))
        idxs = I[0]
    else:
        # Manual cosine similarity
        sims = _cosine_sim(q_emb, _EMBEDDINGS)  # (1, N)
        idxs = np.argsort(-sims[0])[: min(k, _EMBEDDINGS.shape[0])]

    passages: List[str] = []
    for idx in idxs:
        doc = _LEGAL_DOCS[int(idx)]
        src = doc.get("source", "")
        txt = doc.get("text", "")
        if src:
            passages.append(f"[{src}]\n{txt}")
        else:
            passages.append(txt)

    return passages
# Προαιρετικό eager load στο import
try:
    _ensure_ready()
except Exception as e:
    print(f"[legal_rag] Startup init failed (θα γίνει lazy): {e}")
    
