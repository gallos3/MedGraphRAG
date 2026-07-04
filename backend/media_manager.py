import json
import os
import threading
from pathlib import Path
from typing import List, Dict, Any, Optional
import numpy as np
from config import UPLOAD_FOLDER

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
MEDIA_CORPUS_PATH = BASE_DIR / "media_corpus.jsonl"
MEDIA_DIR = Path(UPLOAD_FOLDER) / "media"
os.makedirs(MEDIA_DIR, exist_ok=True)

_MODEL = None
_EMBEDDINGS = None
_INDEX = None
_MEDIA_DOCS: List[Dict[str, Any]] = []

def _load_corpus() -> List[Dict[str, Any]]:
    if not MEDIA_CORPUS_PATH.exists():
        return []
    docs = []
    with MEDIA_CORPUS_PATH.open("r", encoding="utf-8") as f:
        for line in f:
            try:
                obj = json.loads(line.strip())
                if "text" in obj and "file_url" in obj:
                    docs.append(obj)
            except:
                continue
    return docs

def _get_model() -> Any:
    global _MODEL
    if _MODEL is not None:
        return _MODEL
    local_path = BASE_DIR / "local_model"
    model_name = str(local_path) if local_path.exists() else "sentence-transformers/all-MiniLM-L6-v2"
    print(f"[media_manager] Loading model: {model_name}")
    _MODEL = SentenceTransformer(model_name)
    return _MODEL

def build_media_index():
    global _MEDIA_DOCS, _EMBEDDINGS, _INDEX
    _MEDIA_DOCS = _load_corpus()
    if not _MEDIA_DOCS:
        _EMBEDDINGS = np.zeros((0, 384), dtype="float32")
        return

    model = _get_model()
    texts = [doc["text"] for doc in _MEDIA_DOCS]
    print(f"[media_manager] Encoding {len(texts)} media descriptions...")
    emb = model.encode(texts, convert_to_numpy=True)
    _EMBEDDINGS = emb.astype("float32")

    if FAISS_AVAILABLE:
        dim = _EMBEDDINGS.shape[1]
        index = faiss.IndexFlatL2(dim)
        index.add(_EMBEDDINGS)
        _INDEX = index

def add_media(text: str, filename: str, file_type: str) -> str:
    url = f"http://localhost:5050/media/{filename}"
    obj = {
        "text": text,
        "file_url": url,
        "type": file_type
    }
    with MEDIA_CORPUS_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")
    
    # Rebuild index dynamically
    build_media_index()
    return url

def _cosine_sim(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    a_norm = a / (np.linalg.norm(a, axis=1, keepdims=True) + 1e-9)
    b_norm = b / (np.linalg.norm(b, axis=1, keepdims=True) + 1e-9)
    return np.dot(a_norm, b_norm.T)

def search_media(query: str, threshold: float = 0.5) -> Optional[Dict[str, Any]]:
    if _EMBEDDINGS is None or _EMBEDDINGS.shape[0] == 0:
        build_media_index()
    if _EMBEDDINGS is None or _EMBEDDINGS.shape[0] == 0:
        return None

    model = _get_model()
    q_emb = model.encode([query], convert_to_numpy=True).astype("float32")

    if FAISS_AVAILABLE and _INDEX is not None:
        D, I = _INDEX.search(q_emb, 1)
        idx = I[0][0]
    else:
        sims = _cosine_sim(q_emb, _EMBEDDINGS)[0]
        idx = np.argmax(sims)
    
    sim = float(_cosine_sim(q_emb, _EMBEDDINGS[idx:idx+1])[0][0])
    print(f"[media_manager] Best match similarity for '{query}': {sim}")
    
    if sim >= threshold:
        return _MEDIA_DOCS[idx]
    return None
