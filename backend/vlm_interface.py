"""
MedGraphRAG - Vision-Language Model (VLM) Interface
Uses HuggingFace Transformers with Moondream2 for highly robust local image analysis.
"""
import os
from PIL import Image
from typing import Optional

try:
    import torch
    import warnings
    warnings.filterwarnings("ignore")
    from transformers import AutoModelForCausalLM, AutoTokenizer
    import transformers
    transformers.logging.set_verbosity_error()
    TRANSFORMERS_AVAILABLE = True
except ImportError:
    TRANSFORMERS_AVAILABLE = False

_vlm_model = None
_vlm_tokenizer = None

def _load_vlm():
    global _vlm_model, _vlm_tokenizer
    if not TRANSFORMERS_AVAILABLE:
        print("[VLM] Transformers library not available.")
        return False
        
    if _vlm_model is not None and _vlm_tokenizer is not None:
        return True
        
    try:
        print("[VLM] Loading Vision Model (Moondream2 via Transformers)...")
        print("[VLM] If this is the first time, it may take a minute to download weights into cache.")
        model_id = "vikhyatk/moondream2"
        revision = "2024-08-26"
        
        import logging
        logging.getLogger().setLevel(logging.ERROR)
        
        # Use CPU explicitly if no GPU is available
        device = "cuda" if torch.cuda.is_available() else "cpu"
        
        # Load in float16 to cut RAM usage in half (prevents OOM silent crashes on laptops)
        _vlm_model = AutoModelForCausalLM.from_pretrained(
            model_id, 
            trust_remote_code=True, 
            revision=revision,
            torch_dtype=torch.float16
        ).to(device)
        
        _vlm_model.eval() # Set to evaluation mode
        
        _vlm_tokenizer = AutoTokenizer.from_pretrained(model_id, revision=revision)
        
        print("[VLM] Vision Model loaded successfully!")
        return True
    except Exception as e:
        print(f"[VLM] Failed to load Vision Model: {e}")
        return False

def analyze_image(image_path: str, prompt: str = "Describe this medical image in detail. Focus on any pathological findings.") -> str:
    """Analyzes a local image file using Moondream2 via transformers."""
    if not os.path.exists(image_path):
        return f"[VLM Error: Image not found at {image_path}]"
        
    if not _load_vlm():
        return "[VLM Error: Vision model could not be loaded.]"

    try:
        print(f"[VLM] Analyzing image: {os.path.basename(image_path)}...")
        
        image = Image.open(image_path).convert("RGB")
        enc_image = _vlm_model.encode_image(image)
        
        # answer_question is specific to moondream2's API
        answer = _vlm_model.answer_question(enc_image, prompt, _vlm_tokenizer)
        return answer.strip()
        
    except Exception as e:
        print(f"[VLM] Inference Error: {e}")
        return f"[VLM Error: {e}]"
