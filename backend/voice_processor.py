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

    def transcribe(self, audio_path: str) -> str:
        """
        Transcribes an audio file to text using faster-whisper with medical prompting.
        """
        if not os.path.exists(audio_path):
            return ""

        print(f"[VOICE] Transcribing: {audio_path}")
        segments, info = self.model.transcribe(
            audio_path, 
            beam_size=5,
            initial_prompt=self.medical_prompt,
            language="el" # Default to Greek, but Whisper can auto-detect
        )

        full_text = ""
        for segment in segments:
            full_text += segment.text + " "

        return full_text.strip()

# Singleton instance
voice_processor = MedicalVoiceProcessor()
