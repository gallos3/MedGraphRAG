# medical_rag.py
import json
import os
from pathlib import Path
from typing import List, Dict, Any, Optional
import numpy as np
import threading

try:
    import faiss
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

BASE_DIR = Path(__file__).resolve().parent
CORPUS_PATH = BASE_DIR / "medical_corpus.jsonl"

_MODEL = None
_EMBEDDINGS = None
_INDEX = None
_MEDICAL_DOCS: List[Dict[str, Any]] = []

def _load_corpus(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        print(f"[medical_rag] ⚠️ Corpus not found: {path}")
        return []

    docs: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            try:
                obj = json.loads(line.strip())
                if "text" in obj:
                    docs.append(obj)
            except:
                continue
    print(f"[medical_rag] Loaded {len(docs)} passages from {path.name}")
    return docs

def _get_model() -> Any:
    global _MODEL
    if _MODEL is not None:
        return _MODEL
    
    local_path = BASE_DIR / "local_model"
    # MiniLM is small and fast for CPU
    model_name = str(local_path) if local_path.exists() else "sentence-transformers/all-MiniLM-L6-v2"
    print(f"[medical_rag] Loading embedding model: {model_name}")
    _MODEL = SentenceTransformer(model_name)
    return _MODEL

def _build_index():
    global _MEDICAL_DOCS, _EMBEDDINGS, _INDEX
    if _EMBEDDINGS is not None:
        return

    _MEDICAL_DOCS = _load_corpus(CORPUS_PATH)
    if not _MEDICAL_DOCS:
        _EMBEDDINGS = np.zeros((0, 384), dtype="float32")
        return

    # Check for cached embeddings
    emb_cache_path = BASE_DIR / "medical_embeddings.npy"
    if emb_cache_path.exists():
        print("[medical_rag] Loading cached embeddings...")
        _EMBEDDINGS = np.load(str(emb_cache_path))
    else:
        model = _get_model()
        texts = [doc["text"] for doc in _MEDICAL_DOCS]
        print(f"[medical_rag] Computing embeddings for {len(texts)} medical guidelines... (This will take a while, but only happens ONCE)")
        emb = model.encode(texts, convert_to_numpy=True, show_progress_bar=True)
        _EMBEDDINGS = emb.astype("float32")
        print("[medical_rag] Saving embeddings cache to avoid future recomputation...")
        np.save(str(emb_cache_path), _EMBEDDINGS)

    if FAISS_AVAILABLE:
        dim = _EMBEDDINGS.shape[1]
        index = faiss.IndexFlatL2(dim)
        index.add(_EMBEDDINGS)
        _INDEX = index
    else:
        _INDEX = None

def _ensure_ready():
    if _EMBEDDINGS is None:
        _build_index()

def _cosine_sim(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    a_norm = a / (np.linalg.norm(a, axis=1, keepdims=True) + 1e-9)
    b_norm = b / (np.linalg.norm(b, axis=1, keepdims=True) + 1e-9)
    return np.dot(a_norm, b_norm.T)

def search_medical_corpus(question: str, k: int = 3, max_chars: int = 300) -> List[str]:
    if not _preload_done:
        _preload_lock.wait(timeout=30)
    _ensure_ready()
    
    if _EMBEDDINGS is None or _EMBEDDINGS.shape[0] == 0:
        return []

    model = _get_model()
    q_emb = model.encode([question], convert_to_numpy=True).astype("float32")

    if FAISS_AVAILABLE and _INDEX is not None:
        D, I = _INDEX.search(q_emb, min(k, _EMBEDDINGS.shape[0]))
        idxs = I[0]
    else:
        sims = _cosine_sim(q_emb, _EMBEDDINGS)
        idxs = np.argsort(-sims[0])[: min(k, _EMBEDDINGS.shape[0])]

    passages: List[str] = []
    for idx in idxs:
        doc = _MEDICAL_DOCS[int(idx)]
        src = doc.get("source", "")
        # Use max_chars if greater than 0, otherwise return the full passage
        txt = doc.get("text", "")[:max_chars] if max_chars > 0 else doc.get("text", "")
        passages.append(f"[{src}] {txt}")

    return passages

_preload_done = False
_preload_lock = threading.Event()

def _preload_in_background():
    global _preload_done
    try:
        _ensure_ready()
        _preload_done = True
        _preload_lock.set()
    except Exception as e:
        print(f"[medical_rag] ⚠️ Preload failed: {e}")
        _preload_lock.set()

def start_background_preload():
    t = threading.Thread(target=_preload_in_background, daemon=True)
    t.start()
