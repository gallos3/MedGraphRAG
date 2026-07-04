import unittest
import os
import sys

try:
    from pypdf import PdfReader
    HAS_PYPDF = True
except ImportError:
    HAS_PYPDF = False

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from simulation.pdf_generator import PDFReportGenerator, HAS_REPORTLAB

class TestPDFGenerator(unittest.TestCase):
    def setUp(self):
        self.generator = PDFReportGenerator()
        self.session_data = {
            "session_id": "test_sess_123",
            "scenario_id": "test_scenario_abc",
            "cumulative_scores": {"patient_safety": 10},
            "achieved_objectives": ["Identify STEMI"],
            "approved_evidence_used": [
                {"source_type": "ESC", "guideline": "2023", "passage_id": "p123"}
            ],
            "audit_log": [
                {
                    "timestamp": 123456,
                    "node_id": "n1",
                    "selected_option": "A",
                    "semantic_mapping": {
                        "user_input": "give aspirin",
                        "confidence": 0.95,
                        "rationale": "Match"
                    },
                    "score_deltas_applied": {"patient_safety": 10}
                }
            ]
        }
        
        self.scenario_metadata = {
            "title": "Test STEMI",
            "educational_framework": {
                "learning_objectives": ["Identify STEMI", "Give Aspirin"]
            },
            "ground_truth": {
                "true_diagnosis": "Acute STEMI",
                "hidden_findings": "LV Thrombus",
                "disease_severity": "High",
                "culprit_lesion": "LAD"
            },
            "governance": {
                "clinical_review": {"reviewer": "Dr. House", "status": "approved"}
            }
        }

    def _extract_text_from_pdf(self, pdf_path: str) -> str:
        if not HAS_PYPDF: return ""
        reader = PdfReader(pdf_path)
        text = ""
        for page in reader.pages:
            text += page.extract_text() + "\n"
        return text

    def test_learner_report_security(self):
        if not HAS_REPORTLAB: self.skipTest("ReportLab not installed")
        if not HAS_PYPDF: self.skipTest("pypdf not installed")
            
        pdf_path = self.generator.generate_learner_report(self.session_data, self.scenario_metadata)
        self.assertTrue(os.path.exists(pdf_path))
        
        text = self._extract_text_from_pdf(pdf_path)
        
        # Test 1: Validate leakage explicitly
        forbidden_strings = [
            "Acute STEMI", "LV Thrombus", "High", "LAD", 
            "true_diagnosis", "disease_severity", "culprit_lesion", "hidden_findings",
            "Dr. House", "clinical_review", "CONFIDENTIAL"
        ]
        
        for fb in forbidden_strings:
            self.assertNotIn(fb, text, f"SECURITY LEAK: '{fb}' found in Learner Report!")
            
    def test_instructor_report_includes_data(self):
        if not HAS_REPORTLAB: self.skipTest("ReportLab not installed")
        if not HAS_PYPDF: self.skipTest("pypdf not installed")
            
        pdf_path = self.generator.generate_instructor_report(self.session_data, self.scenario_metadata)
        self.assertTrue(os.path.exists(pdf_path))
        
        text = self._extract_text_from_pdf(pdf_path)
        
        # Test 2: Verify instructor receives full context & watermark
        required_strings = [
            "Acute STEMI", "LV Thrombus", "LAD", "Dr. House", "CONFIDENTIAL - FACULTY USE ONLY"
        ]
        for req in required_strings:
            self.assertIn(req, text, f"Missing required string '{req}' in Instructor Report.")

    def test_unicode_greek_support(self):
        """Test Unicode characters (Greek) to ensure ReportLab does not throw rendering exceptions."""
        if not HAS_REPORTLAB: self.skipTest("ReportLab not installed")
        
        # Greek metadata
        self.scenario_metadata["title"] = "Οξύ Έμφραγμα Μυοκαρδίου"
        self.session_data["cumulative_scores"]["Υπερκαλιαιμία"] = 5
        self.session_data["achieved_objectives"].append("Ασπιρίνη 325 mg")
        
        # If the font does not support unicode, SimpleDocTemplate.build() will raise an Exception
        try:
            pdf_path = self.generator.generate_learner_report(self.session_data, self.scenario_metadata)
            self.assertTrue(os.path.exists(pdf_path))
        except Exception as e:
            self.fail(f"Unicode rendering failed: {e}")

    def test_large_report_stress_testing(self):
        """Test pagination and large dataset limits without exceptions."""
        if not HAS_REPORTLAB: self.skipTest("ReportLab not installed")
        
        sizes = [100, 250, 500, 1000]
        base_log = self.session_data["audit_log"][0]
        
        for size in sizes:
            self.session_data["audit_log"] = [base_log for _ in range(size)]
            try:
                pdf_path = self.generator.generate_instructor_report(self.session_data, self.scenario_metadata)
                self.assertTrue(os.path.exists(pdf_path))
                # Validate it actually printed
                size_bytes = os.path.getsize(pdf_path)
                self.assertGreater(size_bytes, 5000, f"Generated PDF for size {size} is too small.")
            except Exception as e:
                self.fail(f"Stress test failed at size {size} entries: {e}")

if __name__ == '__main__':
    unittest.main()
