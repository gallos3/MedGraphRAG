import os
import time
from typing import Dict, Any

try:
    from reportlab.lib.pagesizes import letter
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.lib.colors import lightgrey
    HAS_REPORTLAB = True
except ImportError:
    HAS_REPORTLAB = False

def instructor_watermark(canvas, doc):
    canvas.saveState()
    canvas.setFont('Arial', 40)
    canvas.setFillGray(0.85, 0.5)
    canvas.translate(300, 400)
    canvas.rotate(45)
    canvas.drawCentredString(0, 0, "CONFIDENTIAL - FACULTY USE ONLY")
    canvas.restoreState()

class PDFReportGenerator:
    def __init__(self):
        self.reports_dir = os.path.join(os.path.dirname(__file__), "reports")
        os.makedirs(self.reports_dir, exist_ok=True)
        
        if HAS_REPORTLAB:
            # Register Unicode Font (Arial) to support Greek and special chars
            font_path = "C:/Windows/Fonts/arial.ttf"
            if os.path.exists(font_path):
                pdfmetrics.registerFont(TTFont('Arial', font_path))
                base_font = 'Arial'
            else:
                base_font = 'Helvetica' # Fallback
                
            self.styles = getSampleStyleSheet()
            self.styles.add(ParagraphStyle(name='UnicodeNormal', parent=self.styles['Normal'], fontName=base_font))
            self.styles.add(ParagraphStyle(name='UnicodeTitle', parent=self.styles['Title'], fontName=base_font))
            self.styles.add(ParagraphStyle(name='UnicodeHeading2', parent=self.styles['Heading2'], fontName=base_font))
            self.styles.add(ParagraphStyle(name='UnicodeSubHeading', parent=self.styles['Heading2'], fontName=base_font, spaceAfter=10))

    def _sanitize_filename(self, scenario_id: str, session_id: str, report_type: str) -> str:
        """Creates a deterministic, auditable filename."""
        safe_scen = "".join(c for c in scenario_id if c.isalnum() or c in "._-")
        safe_sess = "".join(c for c in session_id if c.isalnum() or c in "._-")
        return f"{safe_scen}_{safe_sess}_{report_type}.pdf"

    def generate_learner_report(self, session_data: Dict[str, Any], scenario_metadata: Dict[str, Any]) -> str:
        """
        Generates Learner Report.
        Strictly excludes ground_truth, hidden_findings, and rejected pathways.
        """
        if not HAS_REPORTLAB:
            raise RuntimeError("reportlab is required for PDF generation.")
            
        # Ensure we do NOT accidentally fetch ground_truth anywhere in this function scope
        # by simply never querying the dict.
            
        filename = self._sanitize_filename(session_data.get('scenario_id', 'unknown'), session_data.get('session_id', 'unknown'), "learner")
        filepath = os.path.join(self.reports_dir, filename)
        doc = SimpleDocTemplate(filepath, pagesize=letter)
        story = []

        # Header
        story.append(Paragraph(f"Trainee Debrief Report", self.styles['UnicodeTitle']))
        story.append(Paragraph(f"Scenario: {scenario_metadata.get('title', 'Unknown Scenario')}", self.styles['UnicodeHeading2']))
        story.append(Paragraph(f"Completion Date: {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime())}", self.styles['UnicodeNormal']))
        story.append(Spacer(1, 12))

        # Performance Dimensions
        story.append(Paragraph("Performance Dimensions", self.styles['UnicodeHeading2']))
        for k, v in session_data.get("cumulative_scores", {}).items():
            story.append(Paragraph(f"{k.replace('_', ' ').title()}: {v}", self.styles['UnicodeNormal']))
        story.append(Spacer(1, 12))

        # Objectives
        story.append(Paragraph("Achieved Objectives", self.styles['UnicodeHeading2']))
        achieved = session_data.get("achieved_objectives", [])
        if achieved:
            for obj in achieved:
                story.append(Paragraph(f"- {obj}", self.styles['UnicodeNormal']))
        else:
            story.append(Paragraph("None", self.styles['UnicodeNormal']))
        story.append(Spacer(1, 12))
        
        # Determine missed objectives
        story.append(Paragraph("Missed Objectives", self.styles['UnicodeHeading2']))
        all_objs = scenario_metadata.get("educational_framework", {}).get("learning_objectives", [])
        missed = [o for o in all_objs if o not in achieved]
        if missed:
            for obj in missed:
                story.append(Paragraph(f"- {obj}", self.styles['UnicodeNormal']))
        else:
            story.append(Paragraph("None", self.styles['UnicodeNormal']))
        story.append(Spacer(1, 12))

        # Evidence-based feedback & Recommended References
        story.append(Paragraph("Evidence-Based References Used", self.styles['UnicodeHeading2']))
        ev_used = session_data.get("approved_evidence_used", [])
        unique_ev = {f"{e.get('source_type')} - {e.get('guideline')} (ID: {e.get('passage_id')})" for e in ev_used}
        if unique_ev:
            for ev in unique_ev:
                story.append(Paragraph(f"- {ev}", self.styles['UnicodeNormal']))
        else:
            story.append(Paragraph("No specific clinical guidelines were triggered in your pathways.", self.styles['UnicodeNormal']))

        doc.build(story)
        return filepath


    def generate_instructor_report(self, session_data: Dict[str, Any], scenario_metadata: Dict[str, Any]) -> str:
        """
        Generates Instructor Report.
        Includes all learner data PLUS ground truth, hidden findings, audit log, semantic mapping, and reviewer metadata.
        """
        if not HAS_REPORTLAB:
            raise RuntimeError("reportlab is required for PDF generation.")
            
        filename = self._sanitize_filename(session_data.get('scenario_id', 'unknown'), session_data.get('session_id', 'unknown'), "instructor")
        filepath = os.path.join(self.reports_dir, filename)
        doc = SimpleDocTemplate(filepath, pagesize=letter)
        story = []

        # Header
        story.append(Paragraph(f"Instructor Report (CONFIDENTIAL)", self.styles['UnicodeTitle']))
        story.append(Paragraph(f"Scenario: {scenario_metadata.get('title', 'Unknown Scenario')}", self.styles['UnicodeHeading2']))
        story.append(Spacer(1, 12))

        # Ground Truth & Hidden Findings
        story.append(Paragraph("Scenario Ground Truth", self.styles['UnicodeHeading2']))
        gt = scenario_metadata.get("ground_truth", {})
        story.append(Paragraph(f"True Diagnosis: {gt.get('true_diagnosis', 'N/A')}", self.styles['UnicodeNormal']))
        story.append(Paragraph(f"Disease Severity: {gt.get('disease_severity', 'N/A')}", self.styles['UnicodeNormal']))
        story.append(Paragraph(f"Culprit Lesion: {gt.get('culprit_lesion', 'N/A')}", self.styles['UnicodeNormal']))
        story.append(Paragraph(f"Hidden Findings: {gt.get('hidden_findings', 'N/A')}", self.styles['UnicodeNormal']))
        story.append(Spacer(1, 12))

        # Reviewer Metadata
        story.append(Paragraph("Scenario Governance Metadata", self.styles['UnicodeHeading2']))
        gov = scenario_metadata.get("governance", {})
        reviewer = gov.get("clinical_review", {}).get("reviewer", "Unknown")
        status = gov.get("clinical_review", {}).get("status", "Unknown")
        story.append(Paragraph(f"Reviewed By: {reviewer} (Status: {status})", self.styles['UnicodeNormal']))
        story.append(Spacer(1, 12))

        # Learner Stats Snapshot
        story.append(Paragraph("Trainee Outcomes", self.styles['UnicodeHeading2']))
        for k, v in session_data.get("cumulative_scores", {}).items():
            story.append(Paragraph(f"{k.replace('_', ' ').title()}: {v}", self.styles['UnicodeNormal']))
        story.append(Spacer(1, 12))

        # Audit Log & Semantic Mapping History
        story.append(Paragraph("Detailed Audit Log", self.styles['UnicodeHeading2']))
        for i, entry in enumerate(session_data.get("audit_log", [])):
            story.append(Paragraph(f"Step {i+1}: Node '{entry.get('node_id')}'", self.styles['UnicodeSubHeading']))
            
            # Semantic Mapping 
            sm = entry.get("semantic_mapping")
            if sm:
                story.append(Paragraph(f"User Input: '{sm.get('user_input', 'N/A')}'", self.styles['UnicodeNormal']))
                story.append(Paragraph(f"Mapped to: Option {entry.get('selected_option')} (Conf: {sm.get('confidence', 1.0)})", self.styles['UnicodeNormal']))
                story.append(Paragraph(f"Mapper Rationale: {sm.get('rationale', 'N/A')}", self.styles['UnicodeNormal']))
            else:
                story.append(Paragraph(f"Direct Selection: Option {entry.get('selected_option')}", self.styles['UnicodeNormal']))
                
            # Decisions & Math
            story.append(Paragraph(f"Score Deltas: {entry.get('score_deltas_applied')}", self.styles['UnicodeNormal']))
            story.append(Spacer(1, 8))

        doc.build(story, onFirstPage=instructor_watermark, onLaterPages=instructor_watermark)
        return filepath
