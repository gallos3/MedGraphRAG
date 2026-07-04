"""
Simple3 - Report Generator
Generation of Word (.docx) audit reports.
"""

import os
from datetime import datetime
from typing import Dict, List, Optional, Any

from config import (
    BASE_DIR, REPORTS_FOLDER, EXPORT_FOLDER,
    DirectAwardThresholds, EXCLUDED_CPV_CODES, get_threshold_for_cpv
)
from database import execute_cypher, get_predefined_query, run_queries_batch

# =============================================================================
# EXPORT PATH TRACKING
# =============================================================================
_latest_export_path = None

def save_export_path(path: str):
    """Save the path of the latest export."""
    global _latest_export_path
    _latest_export_path = path

def get_latest_export_path() -> Optional[str]:
    """Get the path of the latest export."""
    return _latest_export_path

# =============================================================================
# COMPLIANCE QUERIES (101-108)
# =============================================================================
COMPLIANCE_QUERY_IDS = [101, 102, 103, 104, 105, 106, 107, 108]

def run_compliance_checks(authority: str, year: str) -> Dict[int, List[Dict]]:
    """
    Run all compliance check queries (101-108) for an authority.
    """
    return run_queries_batch(authority, year, COMPLIANCE_QUERY_IDS)

# =============================================================================
# OVER-LIMIT ANALYSIS
# =============================================================================
def analyze_over_limit_cases(results: Dict[int, List[Dict]]) -> Dict[str, Any]:
    """
    Analyze results from compliance queries.
    Groups violations by contractor, CPV, etc.
    """
    analysis = {
        "total_violations": 0,
        "total_amount": 0.0,
        "by_contractor": {},
        "by_cpv": {},
        "by_cpv_class": {},
        "details": []
    }
    
    for qid, records in results.items():
        for record in records:
            analysis["total_violations"] += 1
            
            # Extract values
            amount = record.get("Αξία", record.get("initial_value", 0)) or 0
            contractor = record.get("Ανάδοχος", record.get("company", "Άγνωστος"))
            cpv = record.get("CPV", record.get("cpv_code", ""))
            
            analysis["total_amount"] += float(amount)
            
            # Group by contractor
            if contractor not in analysis["by_contractor"]:
                analysis["by_contractor"][contractor] = {"count": 0, "amount": 0}
            analysis["by_contractor"][contractor]["count"] += 1
            analysis["by_contractor"][contractor]["amount"] += float(amount)
            
            # Group by CPV
            if cpv:
                cpv_class = cpv[:2] if len(cpv) >= 2 else cpv
                
                if cpv not in analysis["by_cpv"]:
                    analysis["by_cpv"][cpv] = {"count": 0, "amount": 0}
                analysis["by_cpv"][cpv]["count"] += 1
                analysis["by_cpv"][cpv]["amount"] += float(amount)
                
                if cpv_class not in analysis["by_cpv_class"]:
                    analysis["by_cpv_class"][cpv_class] = {"count": 0, "amount": 0}
                analysis["by_cpv_class"][cpv_class]["count"] += 1
                analysis["by_cpv_class"][cpv_class]["amount"] += float(amount)
            
            # Store detail
            analysis["details"].append({
                "query_id": qid,
                "contractor": contractor,
                "amount": amount,
                "cpv": cpv
            })
    
    return analysis

# =============================================================================
# WORD DOCUMENT GENERATION
# =============================================================================
def generate_full_audit_report(
    authority: str,
    year: str,
    audit_order: str = "",
    inspectors: str = ""
) -> str:
    """
    Generate a full audit report for an authority.
    
    Args:
        authority: Authority name
        year: Year to audit
        audit_order: Audit order number
        inspectors: Inspector names
    
    Returns:
        Path to generated .docx file
    """
    try:
        from docx import Document
        from docx.shared import Pt, Cm
        from docx.enum.text import WD_ALIGN_PARAGRAPH
    except ImportError:
        raise ImportError("python-docx not installed. Run: pip install python-docx")
    
    # Run compliance checks
    results = run_compliance_checks(authority, year)
    analysis = analyze_over_limit_cases(results)
    
    # Create document
    doc = Document()
    
    # Title
    title = doc.add_heading(f"Έκθεση Ελέγχου - {authority}", level=0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    
    # Metadata
    doc.add_paragraph(f"Έτος ελέγχου: {year}")
    doc.add_paragraph(f"Ημερομηνία έκθεσης: {datetime.now().strftime('%d/%m/%Y')}")
    if audit_order:
        doc.add_paragraph(f"Αριθμός εντολής: {audit_order}")
    if inspectors:
        doc.add_paragraph(f"Επιθεωρητές: {inspectors}")
    
    doc.add_paragraph()  # Blank line
    
    # Summary section
    doc.add_heading("1. Σύνοψη Ευρημάτων", level=1)
    
    summary = doc.add_paragraph()
    summary.add_run(f"Συνολικές παραβάσεις: ").bold = True
    summary.add_run(f"{analysis['total_violations']}\n")
    summary.add_run(f"Συνολικό ποσό: ").bold = True
    summary.add_run(f"{analysis['total_amount']:,.2f}€".replace(",", "."))
    
    # By contractor section
    if analysis["by_contractor"]:
        doc.add_heading("2. Ανάλυση ανά Ανάδοχο", level=1)
        
        table = doc.add_table(rows=1, cols=3)
        table.style = 'Table Grid'
        
        # Header
        hdr_cells = table.rows[0].cells
        hdr_cells[0].text = "Ανάδοχος"
        hdr_cells[1].text = "Πλήθος"
        hdr_cells[2].text = "Ποσό (€)"
        
        # Sort by amount descending
        sorted_contractors = sorted(
            analysis["by_contractor"].items(),
            key=lambda x: x[1]["amount"],
            reverse=True
        )
        
        for contractor, data in sorted_contractors[:20]:  # Top 20
            row_cells = table.add_row().cells
            row_cells[0].text = str(contractor)[:50]
            row_cells[1].text = str(data["count"])
            row_cells[2].text = f"{data['amount']:,.2f}".replace(",", ".")
    
    # By CPV section
    if analysis["by_cpv_class"]:
        doc.add_heading("3. Ανάλυση ανά Κατηγορία CPV", level=1)
        
        table = doc.add_table(rows=1, cols=3)
        table.style = 'Table Grid'
        
        hdr_cells = table.rows[0].cells
        hdr_cells[0].text = "CPV Class"
        hdr_cells[1].text = "Πλήθος"
        hdr_cells[2].text = "Ποσό (€)"
        
        sorted_cpv = sorted(
            analysis["by_cpv_class"].items(),
            key=lambda x: x[1]["amount"],
            reverse=True
        )
        
        for cpv_class, data in sorted_cpv[:15]:
            row_cells = table.add_row().cells
            row_cells[0].text = cpv_class
            row_cells[1].text = str(data["count"])
            row_cells[2].text = f"{data['amount']:,.2f}".replace(",", ".")
    
    # Details section
    if analysis["details"]:
        doc.add_heading("4. Αναλυτικά Ευρήματα", level=1)
        
        for i, detail in enumerate(analysis["details"][:50], 1):  # First 50
            p = doc.add_paragraph()
            p.add_run(f"{i}. ").bold = True
            p.add_run(f"Ανάδοχος: {detail['contractor']} | ")
            p.add_run(f"Ποσό: {detail['amount']:,.2f}€ | ".replace(",", "."))
            p.add_run(f"CPV: {detail['cpv']}")
    
    # Save document
    filename = f"audit_{authority}_{year}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.docx"
    filepath = REPORTS_FOLDER / filename
    doc.save(str(filepath))
    
    save_export_path(str(filepath))
    
    return str(filepath)

# =============================================================================
# BATCH ILLEGAL AWARDS REPORT
# =============================================================================
def run_illegal_award_checks_and_export_docx(year: str = "2024") -> str:
    """
    Run illegal award checks for ALL authorities and export summary report.
    """
    try:
        from docx import Document
        from docx.shared import Pt
        from docx.enum.text import WD_ALIGN_PARAGRAPH
    except ImportError:
        raise ImportError("python-docx not installed")
    
    # Get all authorities with potential violations
    query = '''
    MATCH (a:Authority)-[:AWARDS]->(c:Contract)-[:HAS_PROCEDURE]->(p:ProcedureType)
    WHERE p.description CONTAINS "Απευθείας" 
    AND c.signed_date CONTAINS $year
    AND c.initial_value > 30000
    RETURN DISTINCT a.name as authority
    ORDER BY a.name
    '''
    
    results = execute_cypher(query, {"year": year}, format_output=False)
    
    if not isinstance(results, list):
        results = []
    
    # Create summary document
    doc = Document()
    
    title = doc.add_heading(f"Συγκεντρωτική Έκθεση Ελέγχου Απευθείας Αναθέσεων {year}", level=0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    
    doc.add_paragraph(f"Ημερομηνία: {datetime.now().strftime('%d/%m/%Y')}")
    doc.add_paragraph(f"Πλήθος αναθετουσών αρχών με ευρήματα: {len(results)}")
    doc.add_paragraph()
    
    total_violations = 0
    total_amount = 0.0
    
    for record in results:
        authority = record.get("authority", "")
        if not authority:
            continue
        
        # Get violations for this authority
        check_results = run_compliance_checks(authority, year)
        analysis = analyze_over_limit_cases(check_results)
        
        if analysis["total_violations"] > 0:
            doc.add_heading(authority, level=2)
            doc.add_paragraph(f"Παραβάσεις: {analysis['total_violations']}")
            doc.add_paragraph(f"Ποσό: {analysis['total_amount']:,.2f}€".replace(",", "."))
            
            total_violations += analysis["total_violations"]
            total_amount += analysis["total_amount"]
    
    # Summary at the end
    doc.add_heading("Σύνολο", level=1)
    doc.add_paragraph(f"Συνολικές παραβάσεις: {total_violations}")
    doc.add_paragraph(f"Συνολικό ποσό: {total_amount:,.2f}€".replace(",", "."))
    
    # Save
    filename = f"summary_report_{year}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.docx"
    filepath = EXPORT_FOLDER / filename
    doc.save(str(filepath))
    
    save_export_path(str(filepath))
    
    return str(filepath)

# =============================================================================
# MINIMAL REPORT
# =============================================================================
def generate_minimal_audit_report(authority: str, year: str) -> str:
    """Generate a minimal text-based report."""
    results = run_compliance_checks(authority, year)
    analysis = analyze_over_limit_cases(results)
    
    report = f"""
=== Έκθεση Ελέγχου ===
Αναθέτουσα Αρχή: {authority}
Έτος: {year}
Ημερομηνία: {datetime.now().strftime('%d/%m/%Y')}

Ευρήματα:
- Παραβάσεις: {analysis['total_violations']}
- Συνολικό ποσό: {analysis['total_amount']:,.2f}€

Top 5 Ανάδοχοι:
"""
    
    sorted_contractors = sorted(
        analysis["by_contractor"].items(),
        key=lambda x: x[1]["amount"],
        reverse=True
    )[:5]
    
    for contractor, data in sorted_contractors:
        report += f"  - {contractor}: {data['count']} συμβάσεις, {data['amount']:,.2f}€\n"
    
    return report
