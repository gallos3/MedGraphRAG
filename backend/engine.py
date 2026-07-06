"""
MedGraphRAG - Main Engine
Combines ALL sources for every answer:
  1. Medical guidelines / PubMed passages (FAISS corpus)
  2. Neo4j Knowledge Graph data
  3. Live Web Search (Tavily)
  4. Clinical Simulation Mode (AI Professor)
"""
import re
import random
import unicodedata
from typing import Any, Generator, List, Dict
from medical_rag import search_medical_corpus

def _strip_accents(s: str) -> str:
    return ''.join(c for c in unicodedata.normalize('NFD', s) if unicodedata.category(c) != 'Mn')
from llm_interface import call_llm, stream_llm
from web_search import search_web

SIMULATION_START_TERMS = [
    "scenario", "simulation", "case study", "περιστατικο", 
    "σεναριο", "προσομοιωση", "εξετασε με", "start", "ξεκινα", "new", "case"
]
def detect_intent(question: str, history: List[Dict] = None) -> str:
    q = _strip_accents(question.lower())
    
    # 0. OSCE End Trigger (check first!)
    osce_keywords = ["end simulation", "end case", "finish", "osce", "report card",
                     "τελος", "τέλος", "αξιολόγηση", "βαθμολογία", "αναφορά"]
    import os
    if os.environ.get("SIMULATION_MODE", "graph") != "graph" and any(k in q for k in osce_keywords):
        # Only trigger OSCE if we are already in a simulation
        if history:
            for msg in history[-20:]:
                if msg.get('role') == 'bot':
                    t = msg.get('text', '') + " " + msg.get('question', '')
                    opts = msg.get('options', {})
                    if "first step?" in t or "next step?" in t or opts:
                        return "osce_report"

    # 1. Explicit Simulation keywords
    if any(k in q for k in SIMULATION_START_TERMS):
        return "medical_simulation"

    # 2. History-based Simulation persistence
    if history:
        for msg in reversed(history[-5:]):
            if msg.get('role') == 'bot':
                t = msg.get('text', '') + " " + msg.get('question', '')
                opts = msg.get('options', {})
                if "first step?" in t or "next step?" in t or opts:
                    # If the bot asked a simulation question recently, stay in simulation
                    return "medical_simulation"

    # 3. Medical RAG keywords
    medical_keywords = [
        "guidelines", "protocol", "esc", "aha", "treatment",
        "management", "diagnosis", "recommendation", "level of evidence",
        "class of recommendation", "οδηγίες", "πρωτόκολλο", "αντιμετώπιση"
    ]
    if any(k in q for k in medical_keywords):
        return "medical_rag"
    
    return "medical_graph"


def extract_medical_entity_fast(question: str) -> str:
    stop_words = {
        "what", "which", "how", "is", "are", "the", "a", "an", "of", "for",
        "in", "with", "about", "regarding", "do", "does", "can", "me", "tell",
        "show", "give", "list", "find", "explain", "describe"
    }
    words = question.split()
    candidates = [
        w.strip("?,.:;()")
        for w in words
        if w.lower().strip("?,.:;()") not in stop_words and len(w) > 3
    ]
    for i in range(len(candidates) - 1):
        bigram = f"{candidates[i]} {candidates[i+1]}"
        if re.search(r"[A-Za-z]", bigram):
            return bigram.lower()
    return candidates[0].lower() if candidates else ""


def get_rag_context(question: str) -> str:
    passages = search_medical_corpus(question)
    if not passages:
        return ""
    return "\n".join(passages)


def get_graph_context(question: str) -> str:
    try:
        from database import execute_cypher, get_all_predefined_queries, extract_graph_elements
        from query_matcher import get_query_match

        entity = extract_medical_entity_fast(question)
        queries = get_all_predefined_queries()
        match_result = get_query_match(question, queries, has_entity=bool(entity), threshold=0.65)

        if not match_result:
            return ""

        matched_query, score = match_result
        cypher = matched_query.get("cypher", "")
        if entity and "$name" in cypher:
            cypher = cypher.replace("$name", f'"{entity}"')

        if matched_query.get("output_type") == "graph":
            result = execute_cypher(cypher, format_output=False)
            if isinstance(result, list) and result:
                elements = extract_graph_elements(result)
                return {"action": "show_graph", "data": elements, "text": f"Graph for {entity}"}
            return ""

        result = execute_cypher(cypher, format_output=True)
        if isinstance(result, str) and result.startswith("❌"):
            return ""
        return str(result)
    except Exception as e:
        print(f"[ENGINE] Graph context error: {e}")
        return ""


def get_web_context(question: str) -> str:
    return search_web(question)


# ---------------------------------------------------------------------------
# SOURCE 5: OSCE Report Card
# ---------------------------------------------------------------------------
def build_osce_prompt(history: List[Dict]) -> str:
    """Build a prompt that asks the LLM to generate a structured OSCE evaluation."""
    from rubric import SCENARIO_RUBRICS
    from physiology_engine import _current_diagnosis
    
    scenario_key = (_current_diagnosis or "stemi").upper()
    # Normalize to match keys if necessary (e.g. "heart failure" -> "HEART_FAILURE")
    scenario_key = scenario_key.replace(" ", "_")
    if scenario_key not in SCENARIO_RUBRICS:
        scenario_key = "STEMI"
        
    rubric_data = SCENARIO_RUBRICS[scenario_key]
    checklist_instructions = f"You MUST use the EXACT strings below as the 'item' in your checklist array for {scenario_key}:\n"
    for domain, items in rubric_data.items():
        checklist_instructions += f"[{domain}]: " + ", ".join([f'"{i}"' for i in items]) + "\n"

    history_str = ""
    for idx, msg in enumerate(history):
        role = "Student" if msg.get('role') == 'user' else "Professor"
        history_str += f"[Turn {idx+1}] {role}: {msg.get('text', '')}\n"

    return (
        "You are a STRICT OSCE EXAMINER. Evaluate the student's clinical performance based on the transcript.\n"
        "STRICTNESS RULES:\n"
        "1. DIAGNOSIS: If the student did NOT explicitly state a diagnosis (e.g., 'I think the patient has X'), then 'student_diagnosis' MUST be null/None.\n"
        "2. CHECKLIST EXTRACTION: Look closely at the transcript. If the student performed an action that semantically matches a checklist item, mark it as achieved: true.\n"
        "3. CITATIONS: Provide all citations in a structured array at the end.\n\n"
        f"{checklist_instructions}\n"
        "You MUST respond with a valid JSON object ONLY. No text before or after.\n"
        "Structure:\n"
        "{\n"
        '  "case_summary": "One sentence summary.",\n'
        '  "final_diagnosis": "The correct underlying condition.",\n'
        '  "student_diagnosis": "null if not stated, else the student\'s conclusion.",\n'
        f'  "scenario_type": "{scenario_key}",\n'
        '  "scores": {\n'
        '    "history_taking": {"score": 0, "feedback": "...", "critical_error": false, "checklist": [{"item": "EXACT STRING FROM ABOVE", "achieved": true/false}]},\n'
        '    "physical_examination": {"score": 0, "feedback": "...", "critical_error": false, "checklist": []},\n'
        '    "diagnosis": {"score": 0, "feedback": "...", "critical_error": false, "checklist": []},\n'
        '    "management": {"score": 0, "feedback": "...", "critical_error": false, "checklist": []},\n'
        '    "pharmacology": {"score": 0, "feedback": "...", "critical_error": false, "checklist": []}\n'
        '  },\n'
        '  "overall_score": 0,\n'
        '  "pass": false,\n'
        '  "citations": [{"source": "ESC/PubMed/Web", "passage_id": "...", "section": "..."}]\n'
        "}\n\n"
        f"=== SIMULATION TRANSCRIPT ===\n{history_str}\n"
        "=== END TRANSCRIPT ===\n\n"
        "Respond with JSON ONLY:"
    )


SIMULATION_SYSTEM_PROMPT = (
    "You are a Clinical Simulator. Act ONLY as a Professor at the bedside.\n"
    "STRICT SIMULATION RULES:\n"
    "1. VITALS: Always write vitals clearly when providing them (e.g., BP: 120/80, HR: 70, SpO2: 98%, RR:16, Temp: 37.2C).\n"
    "2. VARIETY: Randomize Age (25-85), Gender, and History for every new case.\n"
    "3. NO SPOILERS: Only provide findings for the SPECIFIC test or action the student requested. "
    "If they ask for a 'Triplex', give echocardiography findings (e.g., wall motion), NOT ECG findings. "
    "Do not reveal the diagnosis early unless the student explicitly asks for it or performs the definitive test.\n"
    "4. CITATIONS (CRITICAL): You MUST cite using the EXACT passage ID (e.g., [ehaf192]). "
    "Do NOT invent citations like '[Source: ESC Guidelines]'.\n"
    "5. PROVIDE FINDINGS: Provide clinical results yourself. Do not ask the student for them.\n"
    "6. CONFLICT AWARENESS: If clinical knowledge or web data contradicts the provided guideline passages, "
    "explicitly state the contradiction as an 'Expert Note' but guide the student based on the Guideline (Primary Source).\n"
    "STRICT FORMAT:\n"
    "A. If STARTING: Age, Gender, History, Chief Complaint, Symptoms, Vitals. End with: 'What is your first step?'\n"
    "B. If CONTINUING: React to student action, provide SPECIFIC findings for that action, cite guidelines, ask 'What is your next step?'\n"
    "C. STOP after the question — do not continue."

)

def build_simulation_prompt(question: str, history: List[Dict], rag_ctx: str) -> str:
    # If starting a new case, ignore history
    is_new = any(w in question.lower() for w in SIMULATION_START_TERMS)
    
    history_str = ""
    if not is_new:
        for msg in history[-8:]:
            role = "Student" if msg['role'] == 'user' else "Professor"
            history_str += f"{role}: {msg['text']}\n"
    
    if is_new:
        instruction = (
            "\n\nCOMMAND: Generate a unique medical case. Provide ONLY Age, Gender, History, Chief Complaint, Symptoms, and Vitals. "
            "End with: 'What is your first step?' and then STOP."
        )
    else:
        if rag_ctx:
            instruction = (
                f"\n\n=== REFERENCE GUIDELINES (USE THESE IDs FOR CITATIONS) ===\n{rag_ctx}\n"
                f"=== END GUIDELINES ===\n\n"
                f"COMMAND: The student just performed: '{question}'.\n"
                "As the Professor, provide the clinical RESULTS of this action.\n"
                "IMPORTANT: Evaluate using ONLY the passage IDs above (e.g. [ehaf192]). "
                "DO NOT write '[Source: ESC Guidelines]' — that is forbidden. Use the exact ID.\n"
                "Describe the patient's current condition and ask: 'What is your next step?'."
            )
        else:
            instruction = (
                f"\n\nCOMMAND: The student just performed: '{question}'.\n"
                "As the Professor, provide the clinical RESULTS of this action. "
                "No guideline passages are available. DO NOT invent passage IDs. Cite as 'Based on clinical knowledge' only.\n"
                "Describe the patient's current condition and ask: 'What is your next step?'."
            )

    return (
        f"=== CONVERSATION LOG ===\n{history_str}\n"
        f"Student's Action: {question}"
        f"{instruction}\n\n"
        f"Professor's Response:"
    )


def build_unified_prompt(question: str, rag_ctx: str, graph_ctx: str, web_ctx: str = "") -> str:
    sections = []
    if rag_ctx:
        sections.append(f"=== CLINICAL GUIDELINES / PUBMED PASSAGES ===\n{rag_ctx}")
    if graph_ctx and isinstance(graph_ctx, str):
        sections.append(f"=== KNOWLEDGE GRAPH DATA (Neo4j) ===\n{graph_ctx}")
    if web_ctx:
        sections.append(f"=== LATEST WEB SEARCH RESULTS ===\n{web_ctx}")

    import datetime
    current_date = datetime.datetime.now().strftime("%A, %Y-%m-%d")

    if sections:
        context_block = "\n\n".join(sections)
        return (
            f"You are a professional medical assistant. Answer the question using the evidence below.\n"
            f"System Information: Today is {current_date}.\n\n"
            f"KNOWLEDGE HIERARCHY (STRICT):\n"
            f"1. PRIMARY: Clinical Guidelines / PubMed Passages. (Highest Authority)\n"
            f"2. SECONDARY: Knowledge Graph Data.\n"
            f"3. TERTIARY: Web Search Results.\n\n"
            f"STRICT RULES:\n"
            f"1. CITATIONS: Cite your sources [Guidelines], [Graph], or [URL].\n"
            f"2. CONFLICT RESOLUTION: If sources disagree (e.g., Guidelines say X but Web says Y), "
            f"you MUST mention this conflict. State: 'While Guidelines recommend X, other sources [URL/Graph] suggest Y.' "
            f"However, always base your primary recommendation on the Guidelines.\n"
            f"3. HIERARCHY: Prioritize Guidelines over everything else for MEDICAL questions.\n"
            f"4. GENERAL QUERIES: If the question is NOT medical (e.g., date, time, general facts) and you have Web Search Results or general knowledge, answer it naturally. Do NOT complain that the clinical guidelines are missing this info.\n\n"
            f"{context_block}\n\n"
            f"QUESTION: {question}"
        )

    return f"System Information: Today is {current_date}.\nAnswer this question accurately: {question}. If it is a medical question, act as a medical assistant. If it is a general question (e.g., date, greetings), just answer it naturally."




def stream_answer(question: str, history: List[Dict] = None, from_voice: bool = False, web_search_enabled: bool = True) -> Generator:
    history = history or []
    intent = detect_intent(question, history)

    # ── OSCE REPORT ──────────────────────────────────────────────────────────
    if intent == "osce_report":
        print("[ENGINE] OSCE Report Card requested.")
        import json as _json
        from llm_interface import call_llm_json
        osce_prompt = build_osce_prompt(history)
        raw = call_llm_json(osce_prompt, max_tokens=800, temperature=0.1)
        # Extract JSON from the response (may have leading/trailing text)
        try:
            if "{" in raw and "}" in raw:
                json_start = raw.index("{")
                json_end = raw.rindex("}") + 1
                osce_data = _json.loads(raw[json_start:json_end])
                
                # --- DETERMINISTIC SCORING (EXTRACT THEN CALCULATE) ---
                if not osce_data:
                    osce_data["extraction_failed"] = True
                else:
                    osce_data["extraction_failed"] = False
                    
                overall_sum = 0
                DOMAINS = ["history_taking", "physical_examination", "diagnosis", "management", "pharmacology"]
                scores_dict = osce_data.get("scores", {})
                flat_checklist = {}
                
                for domain in DOMAINS:
                    data = scores_dict.get(domain, {})
                    if not isinstance(data, dict):
                        data = {}
                        scores_dict[domain] = data
                        
                    checklist = data.get("checklist", [])
                    if checklist:
                        achieved = sum(1 for item in checklist if item.get("achieved", False))
                        calculated_score = int((achieved / len(checklist)) * 100)
                        data["score"] = calculated_score
                        
                        # Flatten for critical error eval
                        for item in checklist:
                            flat_checklist[item.get("item", "")] = item.get("achieved", False)
                    else:
                        data["score"] = 0
                        
                    overall_sum += data["score"]
                
                osce_data["overall_score"] = int(overall_sum / len(DOMAINS))
                    
                # 2. Evaluate Critical Errors using Python rules (not LLM)
                from rubric import evaluate_critical_errors
                from physiology_engine import get_current_vitals
                
                scenario_type = osce_data.get("scenario_type", "STEMI")
                current_vitals = get_current_vitals()
                
                detected_critical_errors = evaluate_critical_errors(
                    scenario_type=scenario_type,
                    transcript_turns=history,
                    checklist_results=flat_checklist,
                    current_vitals=current_vitals
                )
                
                # Update JSON with the real deterministic critical errors
                osce_data["critical_errors_list"] = detected_critical_errors
                critical_errors_count = len(detected_critical_errors)
                
                osce_data["pass"] = bool(osce_data.get("overall_score", 0) >= 70 and critical_errors_count == 0)
                # ------------------------------------------------------
                
                # Retrieve the seed used in this session to log it
                from physiology_engine import get_seed
                osce_data["seed"] = get_seed()

                # --- RESEARCH LOGGING ---
                try:
                    from research_logger import log_osce_evaluation
                    log_osce_evaluation(osce_data, history)
                except Exception as log_err:
                    print(f"[ENGINE] Logging error: {log_err}")
                # ------------------------

                
            else:
                osce_data = {"error": "Invalid LLM output format", "raw": raw}
        except Exception as e:
            osce_data = {"error": f"JSON Parse Error: {e}", "raw": raw}
        yield {
            "type": "action",
            "data": {
                "action": "show_osce_report",
                "report": osce_data,
                "text": "OSCE Report Card generated."
            }
        }
        return


    # Gather context
    if intent == "medical_simulation":
        import os
        sim_mode = os.environ.get("SIMULATION_MODE", "graph")
        if sim_mode == "graph":
            print("[ENGINE] Routing to Graph Simulation Mode...")
            from simulation.integration import handle_graph_simulation_stream
            yield from handle_graph_simulation_stream(question, history)
            return
            
        is_new = any(w in question.lower() for w in SIMULATION_START_TERMS)
        # If new, NO RAG. If follow-up, 3 passages for better evaluation.
        rag_ctx = "" if is_new else "\n".join(search_medical_corpus(question)[:5])
        
        print(f"[ENGINE] Simulation Mode (New Case: {is_new})")
        
        # --- PHYSIOLOGY ENGINE ---
        from physiology_engine import (
            reset_vitals, initialize_vitals, apply_drug, get_vitals_payload,
            detect_drug_in_text, detect_diagnosis_in_text
        )
        
        q_low = question.lower()
        
        # Reset vitals and set a deterministic seed if new simulation
        if is_new:
            case_seed = random.randint(1, 10000)
            from physiology_engine import set_seed, reset_vitals
            set_seed(case_seed)
            reset_vitals()
            print(f"[ENGINE] New case started. Seed set to {case_seed}")
        
        # Check if user administered a drug and update vitals immediately
        drug = detect_drug_in_text(question)
        if drug:
            # Auto-initialize vitals if not done yet (find diagnosis from history or use default)
            from physiology_engine import get_current_vitals
            if get_current_vitals() is None:
                diag_found = None
                if history:
                    for msg in reversed(history[-10:]):
                        if msg.get('role') == 'bot':
                            diag_found = detect_diagnosis_in_text(msg.get('text', ''))
                            if diag_found:
                                break
                init_payload = initialize_vitals(diag_found or "default")
                print(f"[PHYSIOLOGY] Auto-initialized vitals for: {diag_found or 'default'}")
                yield init_payload
            
            vitals_payload = apply_drug(drug)
            if vitals_payload:
                print(f"[PHYSIOLOGY] Drug applied: {drug}")
                yield vitals_payload
        
        # If vitals are not initialized yet (no drug), try to initialize from history
        from physiology_engine import get_current_vitals
        if get_current_vitals() is None and history:
            for msg in reversed(history[-10:]):
                if msg.get('role') == 'bot':
                    diag = detect_diagnosis_in_text(msg.get('text', ''))
                    if diag:
                        vitals_payload = initialize_vitals(diag)
                        print(f"[PHYSIOLOGY] Vitals initialized from history for: {diag}")
                        yield vitals_payload
                        break
        
        # --- Visual Diagnostics Logic ---
        if any(k in q_low for k in ["ecg", "ekg", "ηλεκτροκαρδιογράφημα", "καρδιογράφημα"]):
            try:
                from ecg_generator import generate_ecg_wave
                # Determine pattern (simple heuristic)
                pattern = "normal"
                if any(k in q_low for k in ["st elevation", "stemi", "ανάσπαση"]): pattern = "st_elevation"
                elif any(k in q_low for k in ["depression", "κατάσπαση"]): pattern = "st_depression"
                
                ecg_data = generate_ecg_wave(pattern=pattern)
                yield {
                    "type": "action", 
                    "data": {
                        "action": "show_chart", 
                        "data": {"type": "ecg", "points": ecg_data}, 
                        "text": "📊 Generating real-time ECG waveform..."
                    }
                }
            except Exception as e:
                print(f"[ENGINE] ECG Error: {e}")

        if any(k in q_low for k in ["x-ray", "xray", "ακτινογραφία", "ακτινολογία", "υπέρηχος", "ultrasound", "pocus", "ct", "mri"]):
            try:
                from media_manager import search_media
                # Search local media corpus first
                media_match = search_media(question, threshold=0.3)
                if media_match:
                    yield {
                        "type": "action",
                        "data": {
                            "action": "show_image" if media_match["type"] == "image" else "show_video",
                            "url": media_match["file_url"],
                            "text": f"📷 Local Media Retrieved: {media_match['text']}"
                        }
                    }
                elif any(k in q_low for k in ["x-ray", "xray", "ακτινογραφία"]):
                     # Fallback generic X-ray if no local media matches
                     yield {
                        "type": "action",
                        "data": {
                            "action": "show_image",
                            "url": "https://raw.githubusercontent.com/ieee8023/covid-chestxray-dataset/master/images/000001-1.jpg",
                            "text": "📷 Displaying generic Chest X-ray..."
                        }
                     }
            except Exception as e:
                print(f"[ENGINE] Media Retrieval Error: {e}")

        if any(k in q_low for k in ["blood test", "lab results", "τροπονίνη", "αιματολογικές", "γενική αίματος", "troponin", "blood exam"]):
            # Generate randomized labs for the case
            is_infarction = any(k in q_low for k in ["infarction", "stemi", "ανάσπαση"]) or "chest pain" in q_low
            
            trop_val = round(random.uniform(300.0, 950.0), 1) if is_infarction else round(random.uniform(2.0, 12.0), 1)
            ckmb_val = round(random.uniform(25.0, 60.0), 1) if is_infarction else round(random.uniform(1.0, 4.5), 1)
            hb_val = round(random.uniform(12.5, 15.5), 1)
            
            labs = [
                {"test": "Troponin I", "value": trop_val, "unit": "ng/L", "ref": "< 14", "status": "HIGH" if trop_val > 14 else "NORMAL"},
                {"test": "CK-MB", "value": ckmb_val, "unit": "ng/mL", "ref": "< 5.0", "status": "HIGH" if ckmb_val > 5.0 else "NORMAL"},
                {"test": "Creatinine", "value": round(random.uniform(0.8, 1.2), 1), "unit": "mg/dL", "ref": "0.7 - 1.3", "status": "NORMAL"},
                {"test": "Potassium", "value": round(random.uniform(3.6, 4.8), 1), "unit": "mmol/L", "ref": "3.5 - 5.1", "status": "NORMAL"},
                {"test": "Hemoglobin", "value": hb_val, "unit": "g/dL", "ref": "13.5 - 17.5", "status": "NORMAL"}
            ]
            yield {
                "type": "action",
                "data": {
                    "action": "show_labs",
                    "data": labs,
                    "text": "🧪 The laboratory has processed the blood samples. Here are the results:"
                }
            }

        prompt = build_simulation_prompt(question, history, rag_ctx)
        # Use higher temperature (0.7) for variety
        yield from stream_llm(prompt, max_tokens=400, temperature=0.7, system_prompt=SIMULATION_SYSTEM_PROMPT)
        return

    rag_ctx = get_rag_context(question)

    graph_ctx = get_graph_context(question)
    web_ctx = get_web_context(question) if web_search_enabled else ""
    
    if isinstance(graph_ctx, dict):
        yield graph_ctx
        if rag_ctx or web_ctx:
            prompt = build_unified_prompt(question, rag_ctx, "", web_ctx)
            yield from stream_llm(prompt, max_tokens=1024)
        return

    prompt = build_unified_prompt(question, rag_ctx, graph_ctx, web_ctx)
    yield from stream_llm(prompt, max_tokens=1024)


def agent_answer(question: str, history: List[Dict] = None, from_voice: bool = False, web_search_enabled: bool = True) -> Any:
    history = history or []
    intent = detect_intent(question, history)
    rag_ctx = get_rag_context(question)
    
    if intent == "medical_simulation":
        import os
        sim_mode = os.environ.get("SIMULATION_MODE", "graph")
        if sim_mode == "graph":
            print("[ENGINE] Routing to Graph Simulation Mode...")
            from simulation.integration import handle_graph_simulation_stream
            result = list(handle_graph_simulation_stream(question, history))
            return result[0] if result else "Simulation complete."
            
        prompt = build_simulation_prompt(question, history, rag_ctx)
        return call_llm(prompt, max_tokens=1024, system_prompt=SIMULATION_SYSTEM_PROMPT)

    graph_ctx = get_graph_context(question)
    web_ctx = get_web_context(question) if web_search_enabled else ""
    
    if isinstance(graph_ctx, dict):
        return graph_ctx

    prompt = build_unified_prompt(question, rag_ctx, graph_ctx, web_ctx)
    return call_llm(prompt, max_tokens=1024)


def answer_question(question: str, history: List[Dict] = None, from_voice: bool = False, web_search_enabled: bool = True) -> Any:
    return agent_answer(question, history, from_voice=from_voice, web_search_enabled=web_search_enabled)
