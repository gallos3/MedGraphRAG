"""
MedGraphRAG - Flask Server
"""

import os
import sys

# =============================================================================
# DETECT IF WE'RE IN THE RELOADER'S CHILD PROCESS
# =============================================================================
IS_WORKER_PROCESS = os.environ.get('WERKZEUG_RUN_MAIN') == 'true'

# =============================================================================
# FLASK APP SETUP
# =============================================================================
from flask import Flask, request, jsonify, send_file, send_from_directory
from flask_cors import CORS
from werkzeug.utils import secure_filename

app = Flask(__name__)
CORS(app, resources={r"/*": {
    "origins": "*",
    "methods": ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    "allow_headers": ["Content-Type", "Authorization"]
}})

# Register Phase 7 Expert API
from simulation.expert_api import expert_bp
app.register_blueprint(expert_bp)

# =============================================================================
# HEAVY MODULE LOADING - ΜΟΝΟ ΣΤΟ WORKER PROCESS
# =============================================================================
if IS_WORKER_PROCESS:
    print("\n[STARTUP] Worker process - loading modules...")
    
    # Medical RAG
    from medical_rag import search_medical_corpus
    print("   medical_rag loaded")
    
    # Engine imports
    from engine import answer_question
    print("   engine loaded")
    
    # Voice Processor
    from voice_processor import voice_processor
    print("   voice_processor loaded")

    
    print("[STARTUP] All modules loaded!\n")
    
    # Background Preload
    from medical_rag import start_background_preload
    start_background_preload()
else:
    print("\n[STARTUP] Parent process - skipping module loading...")
    print("   (Modules will load in worker process after reloader starts)\n")

# =============================================================================
# CONFIG
# =============================================================================
from config import (
    UPLOAD_FOLDER,
    API_PORT,
    is_dangerous_query,
)

os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# =============================================================================
# STREAMING ENDPOINT
# =============================================================================
from streaming_endpoint import add_streaming_routes
add_streaming_routes(app)

# =============================================================================
# MAIN ENDPOINT - Ask Question
# =============================================================================
@app.route("/ask", methods=["POST"])
def ask():
    """Handle natural language questions."""
    from engine import answer_question  
    
    data = request.get_json()
    question = data.get("question", "").strip()
    previous = data.get("previous_question", "").strip()
    from_voice = bool(data.get("from_voice"))

    if not question:
        return jsonify({"error": "Άδεια ερώτηση."}), 400

    if is_dangerous_query(question):
        return jsonify({
            "result": "H entolh soy θεωρήθηκε επικίνδυνη και δεν εκτελέστηκε."
        }), 400

    print(f"\n[User] {question}")
    
    # Check if web search is allowed by the client
    web_search_enabled = bool(data.get("webSearch", True))
    
    response = answer_question(question, previous, from_voice=from_voice, web_search_enabled=web_search_enabled)

    if isinstance(response, dict):
        return jsonify(response)
    else:
        return jsonify({"result": response, "text": response})

# =============================================================================
# VOICE ENDPOINT - Transcription + Question
# =============================================================================
@app.route("/ask_voice", methods=["POST"])
def ask_voice():
    """Handle audio file uploads, transcribe, and then ask."""
    from engine import answer_question
    from voice_processor import voice_processor
    import tempfile

    if "audio" not in request.files:
        return jsonify({"error": "No audio file provided"}), 400

    audio_file = request.files["audio"]
    # history = request.form.get("history", "[]") # Optional history as JSON string
    web_search_enabled = request.form.get("webSearch", "true").lower() == "true"

    # Save to temp file
    with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp:
        audio_file.save(tmp.name)
        tmp_path = tmp.name

    try:
        # 1. Transcribe
        transcript = voice_processor.transcribe(tmp_path)
        print(f"\n[Voice Transcript] {transcript}")

        if not transcript.strip():
            return jsonify({"error": "Δεν αναγνωρίστηκε ομιλία."}), 400

        # 2. Process via Engine
        # For now, we pass empty history or parse it if available
        response = answer_question(transcript, history=[], from_voice=True, web_search_enabled=web_search_enabled)

        # Cleanup
        os.remove(tmp_path)

        if isinstance(response, dict):
            # Include the transcript in the response so the UI can show what it heard
            response["transcript"] = transcript
            return jsonify(response)
        else:
            return jsonify({
                "result": response, 
                "text": response, 
                "transcript": transcript
            })

    except Exception as e:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        print(f"[VOICE ERROR] {e}")
        return jsonify({"error": str(e)}), 500

# =============================================================================
# CONVERSATIONAL AUTHORING ENDPOINTS (PHASE 4A)
# =============================================================================
@app.route("/authoring/chat", methods=["POST"])
def authoring_chat():
    from simulation.authoring_agent import AuthoringAgent
    data = request.get_json()
    session_id = data.get("session_id", "default_session")
    message = data.get("message", "").strip()

    if not message:
        return jsonify({"error": "Empty message."}), 400

    agent = AuthoringAgent(session_id)
    response_text = agent.process_message(message)
    
    return jsonify({
        "result": response_text,
        "state": agent.state.dict()
    })

@app.route("/authoring/voice", methods=["POST"])
def authoring_voice():
    from simulation.authoring_agent import AuthoringAgent
    from voice_processor import voice_processor
    import tempfile

    if "audio" not in request.files:
        return jsonify({"error": "No audio file provided"}), 400

    audio_file = request.files["audio"]
    session_id = request.form.get("session_id", "default_session")

    with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp:
        audio_file.save(tmp.name)
        tmp_path = tmp.name

    try:
        # Transcribe with dynamic prompt injection
        transcript = voice_processor.transcribe(tmp_path, session_id=session_id)
        os.remove(tmp_path)

        if not transcript.strip():
            return jsonify({"error": "No speech recognized."}), 400

        # Pass transcript to Agent
        agent = AuthoringAgent(session_id)
        response_text = agent.process_message(transcript)

        return jsonify({
            "result": response_text,
            "transcript": transcript,
            "state": agent.state.dict()
        })
    except Exception as e:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        return jsonify({"error": str(e)}), 500
# =============================================================================
# STATIC FILES & HEALTH
# =============================================================================
@app.route("/media/<path:filename>")
def serve_media(filename):
    from config import UPLOAD_FOLDER
    media_dir = os.path.join(UPLOAD_FOLDER, "media")
    return send_from_directory(media_dir, filename)

@app.route("/upload_media", methods=["POST"])
def upload_media_endpoint():
    from config import UPLOAD_FOLDER
    import uuid
    from media_manager import add_media
    
    if "file" not in request.files:
        return jsonify({"error": "No file provided"}), 400
        
    file = request.files["file"]
    description = request.form.get("description", "").strip()
    
    if file.filename == "":
        return jsonify({"error": "No selected file"}), 400
        
    if not description:
        return jsonify({"error": "Description is required for Media RAG"}), 400

    # Ensure safe filename and unique ID
    from werkzeug.utils import secure_filename
    ext = file.filename.rsplit('.', 1)[1].lower() if '.' in file.filename else ''
    filename = f"{uuid.uuid4().hex[:8]}_{secure_filename(file.filename)}"
    
    media_dir = os.path.join(UPLOAD_FOLDER, "media")
    file_path = os.path.join(media_dir, filename)
    file.save(file_path)
    
    # Run Local VLM Analysis if it's an image
    vlm_analysis = ""
    if ext in ['jpg', 'jpeg', 'png']:
        try:
            from vlm_interface import analyze_image
            print(f"[VLM] Processing newly uploaded image: {filename}")
            vlm_text = analyze_image(file_path)
            if vlm_text and not vlm_text.startswith("[VLM Error"):
                vlm_analysis = f"\n\n[AI VLM RADIOLOGY REPORT]: {vlm_text}"
                print(f"[VLM] Analysis complete: {vlm_text[:50]}...")
        except Exception as e:
            print(f"[VLM] Failed to run vision analysis during upload: {e}")
            
    final_description = description + vlm_analysis
    
    file_type = "video" if ext in ['mp4', 'webm', 'ogg'] else "image"
    
    # Add to RAG index
    url = add_media(final_description, filename, file_type)
    
    return jsonify({
        "message": "Media uploaded and indexed successfully!" + (" (VLM Analysis Added)" if vlm_analysis else ""),
        "url": url,
        "type": file_type,
        "vlm_analysis": vlm_text if ext in ['jpg', 'jpeg', 'png'] else None
    })

@app.route("/health")
def health():
    return jsonify({"status": "ok", "message": "MedGraphRAG API is running"})

# =============================================================================
# MAIN
# =============================================================================
if __name__ == "__main__":
    print(f"MedGraphRAG API Server running on port {API_PORT}")
    
    # ⚠️ ΑΣΦΑΛΕΙΑ: host="127.0.0.1" σημαίνει ότι ΜΟΝΟ ο δικός σας υπολογιστής
    # μπορεί να μπει. Το 0.0.0.0 επέτρεπε πρόσβαση από όλο το τοπικό δίκτυο (LAN).
    # debug=False για να μην υπάρχει backdoor μέσω του Werkzeug debugger.
    app.run(debug=False, port=API_PORT, host="127.0.0.1")
