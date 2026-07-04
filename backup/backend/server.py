"""
Simple3 - Flask Server
REST API endpoints for the procurement audit tool.
"""

import os
from flask import Flask, request, jsonify, send_file, send_from_directory
from flask_cors import CORS

from config import UPLOAD_FOLDER, REPORTS_FOLDER, EXPORT_FOLDER, API_PORT, is_dangerous_query
from engine import (
    answer_question,
    generate_full_audit_report,
    run_illegal_award_checks_and_export_docx,
    get_latest_export_path
)

# =============================================================================
# APP SETUP
# =============================================================================
app = Flask(__name__)
CORS(app)

# Ensure directories exist
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(REPORTS_FOLDER, exist_ok=True)
os.makedirs(EXPORT_FOLDER, exist_ok=True)

# =============================================================================
# MAIN ENDPOINT - Ask Question
# =============================================================================
@app.route("/ask", methods=["POST"])
def ask():
    """Handle natural language questions."""
    data = request.get_json()
    question = data.get("question", "").strip()
    previous = data.get("previous_question", "").strip()
    
    if not question:
        return jsonify({"error": "Άδεια ερώτηση."}), 400
    
    if is_dangerous_query(question):
        return jsonify({
            "result": "⚠️ Η εντολή σου θεωρήθηκε επικίνδυνη και δεν εκτελέστηκε."
        }), 400
    
    print(f"\n[User] {question}")
    
    response = answer_question(question, previous)
    
    if isinstance(response, dict):
        return jsonify(response)
    else:
        return jsonify({"result": response, "text": response})

# =============================================================================
# FILE UPLOAD - CSV
# =============================================================================
@app.route("/upload_csv", methods=["POST"])
def upload_csv():
    """Handle CSV file uploads."""
    if 'file' not in request.files:
        return jsonify({"message": "❌ Δεν βρέθηκε αρχείο."}), 400
    
    file = request.files["file"]
    if file.filename == "":
        return jsonify({"message": "❌ Δεν επιλέχθηκε αρχείο."}), 400
    
    save_path = os.path.join(UPLOAD_FOLDER, file.filename)
    
    try:
        file.save(save_path)
        print(f"✅ Αρχείο αποθηκεύτηκε: {save_path}")
        
        # Try to analyze if csv_ingestion exists
        try:
            from csv_ingestion import analyze_csv
            result = analyze_csv(save_path)
            return jsonify({
                "message": f"✅ Το αρχείο '{file.filename}' ανέβηκε και αναλύθηκε.",
                "suggested_mapping": result.get("suggested_mapping", {}),
                "cypher_preview": result.get("cypher_preview", "")
            })
        except ImportError:
            return jsonify({
                "message": f"✅ Το αρχείο '{file.filename}' ανέβηκε επιτυχώς."
            })
    
    except Exception as e:
        print(f"❌ Σφάλμα: {e}")
        return jsonify({"message": f"❌ Σφάλμα: {str(e)}"}), 500

# =============================================================================
# EXPORT ENDPOINTS
# =============================================================================
@app.route("/export_docx")
def export_docx():
    """Generate and download audit report for specific authority."""
    authority = request.args.get("authority", "")
    year = request.args.get("year", "2024")
    audit_order = request.args.get("audit_order_number", "")
    inspectors = request.args.get("inspectors", "")
    
    if not authority:
        return jsonify({"error": "Απαιτείται αναθέτουσα αρχή"}), 400
    
    try:
        filepath = generate_full_audit_report(authority, year, audit_order, inspectors)
        return send_file(filepath, as_attachment=True)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/export_summary")
def export_summary():
    """Generate and download summary report for all authorities."""
    year = request.args.get("year", "2024")
    
    try:
        filepath = run_illegal_award_checks_and_export_docx(year)
        return send_file(filepath, as_attachment=True)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/latest_export")
def download_latest_export():
    """Download the most recent export."""
    path = get_latest_export_path()
    
    if not path or not os.path.exists(path):
        return "❌ Δεν βρέθηκε αρχείο για κατέβασμα.", 404
    
    return send_file(path, as_attachment=True)

# =============================================================================
# STATIC FILE SERVING
# =============================================================================
@app.route("/reports/<path:filename>")
def download_report(filename):
    """Serve report files."""
    return send_from_directory(str(REPORTS_FOLDER), filename)

@app.route("/exports/<path:filename>")
def download_export(filename):
    """Serve export files."""
    return send_from_directory(str(EXPORT_FOLDER), filename)

# =============================================================================
# HEALTH CHECK
# =============================================================================
@app.route("/health")
def health():
    """Health check endpoint."""
    return jsonify({"status": "ok", "message": "Simple3 API is running"})

# =============================================================================
# MAIN
# =============================================================================
if __name__ == "__main__":
    print(f"""
    ╔════════════════════════════════════════╗
    ║     Simple3 - Procurement Audit Tool   ║
    ║     API running on port {API_PORT}            ║
    ╚════════════════════════════════════════╝
    """)
    app.run(debug=True, port=API_PORT, host="0.0.0.0")
