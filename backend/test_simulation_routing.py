"""
Regression tests for simulation routing — covering both the Python generator
layer AND the SSE transport layer that the frontend actually consumes.
"""
import unittest
import os
import json
from unittest.mock import patch, MagicMock

from engine import detect_intent, stream_answer, SIMULATION_START_TERMS
from simulation.integration import _session_manager
from streaming_endpoint import create_sse_event


def _make_mock_runtime():
    """Create a fully specified mock runtime that won't produce MagicMock leaks."""
    mock_runtime = MagicMock()
    mock_runtime.state = MagicMock()
    mock_runtime.state.session_id = "test_session_123"
    mock_runtime.state.current_node = "n1"
    mock_runtime.state.physiology_state = {
        "hr": 104, "sbp": 93, "dbp": 61,
        "spo2": 94, "rr": 21, "temp": 37.3
    }
    mock_runtime.scenario = {"title": "Acute Anterior STEMI"}
    mock_runtime.get_current_node_data.return_value = {
        "status": "RUNNING",
        "clinical_state": {"patient_status": "Dizzy, severe chest pain"},
        "question": "What is your immediate next step?",
        "options": {"A": {"text": "Administer 300mg Aspirin PO"}}
    }
    return mock_runtime


class TestIntentDetection(unittest.TestCase):
    """Test 1: detect_intent -> medical_simulation for all start terms."""

    def test_greek_prosomeiosi(self):
        self.assertEqual(
            detect_intent("δώσε μου μια προσομοίωση για οξύ έμφραγμα μυοκαρδίου"),
            "medical_simulation"
        )

    def test_english_simulation(self):
        self.assertEqual(detect_intent("start a simulation"), "medical_simulation")

    def test_greek_senario(self):
        self.assertEqual(detect_intent("νέο σενάριο STEMI"), "medical_simulation")

    def test_non_simulation_query(self):
        self.assertNotEqual(detect_intent("what are the ESC guidelines for HF?"), "medical_simulation")


class TestStreamAnswerYieldFormat(unittest.TestCase):
    """Tests 3-5: Verify stream_answer yields structured dicts, not bare strings."""

    def setUp(self):
        os.environ["SIMULATION_MODE"] = "graph"
        _session_manager.active_sessions.clear()

    @patch("simulation.integration.call_llm_json")
    @patch("simulation.integration.call_llm")
    @patch("simulation.integration.SessionManager.start_session")
    @patch("engine.search_medical_corpus")
    def test_yields_update_vitals_action(self, mock_rag, mock_start, mock_call_llm, mock_call_llm_json):
        """Test 3: update_vitals event emitted."""
        mock_start.return_value = _make_mock_runtime()
        mock_call_llm.return_value = "Mocked clinical narrative from LLM."
        mock_call_llm_json.return_value = '{"option_id": "A", "status": "auto_select"}'
        question = "δώσε μου μια προσομοίωση για οξύ έμφραγμα μυοκαρδίου"

        responses = list(stream_answer(question))

        # Find the update_vitals event
        vitals_events = [r for r in responses if isinstance(r, dict)
                         and r.get("type") == "action"
                         and r.get("data", {}).get("action") == "update_vitals"]
        self.assertGreaterEqual(len(vitals_events), 1, "No update_vitals action yielded")

        v = vitals_events[0]["data"]["vitals"]
        self.assertIn("hr", v)
        self.assertIn("bp", v)
        self.assertIn("spo2", v)
        self.assertIn("status", v)

    @patch("simulation.integration.call_llm_json")
    @patch("simulation.integration.call_llm")
    @patch("simulation.integration.SessionManager.start_session")
    @patch("engine.search_medical_corpus")
    def test_yields_simulation_node_action(self, mock_rag, mock_start, mock_call_llm, mock_call_llm_json):
        """Test 4: simulation_node event emitted."""
        mock_start.return_value = _make_mock_runtime()
        mock_call_llm.return_value = "Mocked clinical narrative from LLM."
        mock_call_llm_json.return_value = '{"option_id": "A", "status": "auto_select"}'
        question = "δώσε μου μια προσομοίωση για οξύ έμφραγμα μυοκαρδίου"

        responses = list(stream_answer(question))

        sim_events = [r for r in responses if isinstance(r, dict)
                      and r.get("type") == "action"
                      and r.get("data", {}).get("action") == "simulation_node"]
        self.assertGreaterEqual(len(sim_events), 1, "No simulation_node action yielded")

        payload = sim_events[0]["data"]
        self.assertIn("narrative", payload)
        self.assertIn("question", payload)
        self.assertIn("options", payload)
        self.assertIn("node_id", payload)
        self.assertEqual(payload["question"], "What is your immediate next step?")
        self.assertIn("A", payload["options"])
        self.assertEqual(payload["narrative"], "Mocked clinical narrative from LLM.")

    @patch("simulation.integration.call_llm_json")
    @patch("simulation.integration.call_llm")
    @patch("simulation.integration.SessionManager.start_session")
    @patch("engine.search_medical_corpus")
    def test_no_bare_string_yields(self, mock_rag, mock_start, mock_call_llm, mock_call_llm_json):
        """Test 5: No fallback to generic token-only rendering."""
        mock_start.return_value = _make_mock_runtime()
        mock_call_llm.return_value = "Mocked clinical narrative from LLM."
        mock_call_llm_json.return_value = '{"option_id": "A", "status": "auto_select"}'
        question = "δώσε μου μια προσομοίωση για οξύ έμφραγμα μυοκαρδίου"

        responses = list(stream_answer(question))

        bare_strings = [r for r in responses if isinstance(r, str)]
        self.assertEqual(len(bare_strings), 0,
                         f"Bare strings leaked through: {bare_strings[:2]}")

    @patch("simulation.integration.call_llm_json")
    @patch("simulation.integration.call_llm")
    @patch("simulation.integration.SessionManager.start_session")
    @patch("engine.search_medical_corpus")
    def test_rag_never_called(self, mock_rag, mock_start, mock_call_llm, mock_call_llm_json):
        """Original regression guard: FAISS must never be invoked."""
        mock_start.return_value = _make_mock_runtime()
        mock_call_llm.return_value = "Mocked clinical narrative from LLM."
        mock_call_llm_json.return_value = '{"option_id": "A", "status": "auto_select"}'
        question = "δώσε μου μια προσομοίωση για οξύ έμφραγμα μυοκαρδίου"

        list(stream_answer(question))
        mock_rag.assert_not_called()



class TestSSETransportLayer(unittest.TestCase):
    """Test 2 & 6: Verify SSE events carry correct intent and structured payloads.
    
    These tests simulate what streaming_endpoint.py does: they take the output
    of stream_answer(), format it the same way the Flask route does, and then
    parse the resulting SSE lines — exactly as the frontend would.
    """

    def setUp(self):
        os.environ["SIMULATION_MODE"] = "graph"
        _session_manager.active_sessions.clear()

    def _simulate_sse_stream(self, question, history=None):
        """Reproduce the SSE formatting logic from streaming_endpoint.py."""
        history = history or []
        intent = detect_intent(question, history)
        sse_lines = []

        # Start event
        sse_lines.append(create_sse_event("start", {"intent": intent}))

        # Stream answer items
        for item in stream_answer(question, history=history):
            if isinstance(item, dict):
                if item.get('type') == 'action':
                    sse_lines.append(f"data: {json.dumps(item)}\n\n")
                else:
                    sse_lines.append(f"data: {json.dumps({'type': 'action', **item})}\n\n")
            elif isinstance(item, str) and item:
                sse_lines.append(create_sse_event("token", item))

        # End event
        sse_lines.append(create_sse_event("end"))
        return sse_lines

    def _parse_sse(self, sse_lines):
        """Parse SSE lines into JSON objects, exactly as the frontend does."""
        events = []
        for line in sse_lines:
            for part in line.strip().split("\n"):
                part = part.strip()
                if part.startswith("data:"):
                    json_str = part[len("data:"):].strip()
                    if json_str:
                        events.append(json.loads(json_str))
        return events

    @patch("simulation.integration.call_llm_json")
    @patch("simulation.integration.call_llm")
    @patch("simulation.integration.SessionManager.start_session")
    @patch("engine.search_medical_corpus")
    def test_sse_start_carries_simulation_intent(self, mock_rag, mock_start, mock_call_llm, mock_call_llm_json):
        """Test 2: SSE start event carries medical_simulation."""
        mock_start.return_value = _make_mock_runtime()
        mock_call_llm.return_value = "Mocked clinical narrative from LLM."
        mock_call_llm_json.return_value = '{"option_id": "A", "status": "auto_select"}'
        question = "δώσε μου μια προσομοίωση για οξύ έμφραγμα μυοκαρδίου"

        sse_lines = self._simulate_sse_stream(question)
        events = self._parse_sse(sse_lines)

        start_events = [e for e in events if e.get("type") == "start"]
        self.assertEqual(len(start_events), 1)
        self.assertEqual(start_events[0]["intent"], "medical_simulation",
                         f"Start event has wrong intent: {start_events[0]}")

    @patch("simulation.integration.call_llm_json")
    @patch("simulation.integration.call_llm")
    @patch("simulation.integration.SessionManager.start_session")
    @patch("engine.search_medical_corpus")
    def test_sse_contains_structured_simulation_payload(self, mock_rag, mock_start, mock_call_llm, mock_call_llm_json):
        """Test 6: Browser receives structured simulation payload."""
        mock_start.return_value = _make_mock_runtime()
        mock_call_llm.return_value = "Mocked clinical narrative from LLM."
        mock_call_llm_json.return_value = '{"option_id": "A", "status": "auto_select"}'
        question = "δώσε μου μια προσομοίωση για οξύ έμφραγμα μυοκαρδίου"

        sse_lines = self._simulate_sse_stream(question)
        events = self._parse_sse(sse_lines)

        # Must contain update_vitals
        vitals_events = [e for e in events
                         if e.get("type") == "action"
                         and e.get("data", {}).get("action") == "update_vitals"]
        self.assertGreaterEqual(len(vitals_events), 1, "SSE stream missing update_vitals")

        # Must contain simulation_node
        sim_events = [e for e in events
                      if e.get("type") == "action"
                      and e.get("data", {}).get("action") == "simulation_node"]
        self.assertGreaterEqual(len(sim_events), 1, "SSE stream missing simulation_node")

        # Must NOT contain any token events (no bare string leakage)
        token_events = [e for e in events if e.get("type") == "token"]
        self.assertEqual(len(token_events), 0,
                         f"Token events leaked into simulation stream: {token_events[:2]}")

        # Must end properly
        end_events = [e for e in events if e.get("type") == "end"]
        self.assertEqual(len(end_events), 1)


if __name__ == "__main__":
    unittest.main()
