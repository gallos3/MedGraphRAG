import os
from faster_whisper import WhisperModel
from medical_entities import DISEASES, DRUGS, EXAMS

class MedicalVoiceProcessor:
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(MedicalVoiceProcessor, cls).__new__(cls)
            # Initialize the model once
            # device="cpu" or "cuda", compute_type="int8" or "float16"
            print("[VOICE] Loading Whisper model (small)...")
            cls._instance.model = WhisperModel("small", device="cpu", compute_type="int8")
            
            # Prepare the medical prompt to boost accuracy
            # We combine key terms from our dictionaries
            medical_terms = DISEASES[:30] + DRUGS[:30] + EXAMS[:30]
            # Add Greek equivalents if we had them, or just use the English ones 
            # as Whisper handles English prompts well to guide multilingual transcription.
            cls._instance.medical_prompt = "Medical simulation, clinical case. Terms: " + ", ".join(medical_terms)
            print(f"[VOICE] Model loaded. Medical prompt size: {len(cls._instance.medical_prompt)} chars")
            
        return cls._instance

    def transcribe(self, audio_path: str, session_id: str = None) -> str:
        \"\"\"
        Transcribes an audio file to text using faster-whisper with medical prompting.
        \"\"\"
        if not os.path.exists(audio_path):
            return \"\"

        # Dynamic prompt injection based on AuthoringState
        dynamic_prompt = self.medical_prompt
        if session_id:
            try:
                from simulation.authoring_agent import get_authoring_state
                state = get_authoring_state(session_id)
                if state.constraint_package and state.target_disease:
                    # Inject disease, symptoms, and drugs from constraint package
                    terms = [state.target_disease]
                    if \"disease_context\" in state.constraint_package:
                        ctx = state.constraint_package[\"disease_context\"]
                        terms.extend([s[\"name\"] for s in ctx.get(\"symptoms\", [])])
                        terms.extend([t[\"name\"] for t in ctx.get(\"treatments\", [])])
                        terms.extend([e[\"name\"] for e in ctx.get(\"exams\", [])])
                    
                    if terms:
                        dynamic_prompt = \"Medical scenario context: \" + \", \".join(set(terms))[:1000] # Whisper prompt limit
                        print(f\"[VOICE] Using dynamic AuthoringState prompt: {dynamic_prompt}\")
            except Exception as e:
                print(f\"[VOICE] Failed to inject dynamic prompt: {e}\")

        print(f\"[VOICE] Transcribing: {audio_path}\")
        segments, info = self.model.transcribe(
            audio_path, 
            beam_size=5,
            initial_prompt=dynamic_prompt,
            language=\"el\" # Default to Greek, but Whisper can auto-detect
        )

        full_text = \"\"
        for segment in segments:
            full_text += segment.text + \" \"

        return full_text.strip()

# Singleton instance
voice_processor = MedicalVoiceProcessor()
