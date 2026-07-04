import json
import time
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET
from database import get_driver
from llm_interface import call_llm

# -----------------------------------------------------------
# CONFIGURATION
# -----------------------------------------------------------
CARDIOLOGY_TOPICS = [
    "hypertension management guidelines",
    "echocardiography clinical cases",
    "ventricular arrhythmias emergency",
    "tachycardias diagnosis and treatment",
    "atrial fibrillation stroke prevention",
    "unstable angina acute management",
    "chest pain differential diagnosis ED",
    "palpitations clinical evaluation",
    "syncope workup emergency department",
    "dyspnea cardiac vs pulmonary causes",
    "pulmonary embolism diagnosis guidelines",
    "acute myocardial infarction primary PCI"
]
MAX_RESULTS_PER_TOPIC = 10  # Σύνολο ~120 άρθρα

# -----------------------------------------------------------
# PUBMED API HELPERS
# -----------------------------------------------------------
def search_pubmed(query, retmax=10):
    url = f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?db=pubmed&term={urllib.parse.quote(query)}&retmax={retmax}&usehistory=y"
    with urllib.request.urlopen(url) as response:
        content = response.read().decode('utf-8')
        root = ET.fromstring(content)
        ids = [id_elem.text for id_elem in root.findall(".//Id")]
        return ids

def fetch_abstract(pmid):
    url = f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pubmed&id={pmid}&retmode=xml"
    try:
        with urllib.request.urlopen(url) as response:
            content = response.read().decode('utf-8')
            root = ET.fromstring(content)
            
            title = root.find(".//ArticleTitle")
            title_text = title.text if title is not None else "No Title"
            
            abstract_texts = root.findall(".//AbstractText")
            abstract_text = " ".join([elem.text for elem in abstract_texts if elem.text])
            
            year_elem = root.find(".//PubDate/Year")
            year = year_elem.text if year_elem is not None else "Unknown"
            
            return {
                "pmid": pmid,
                "title": title_text,
                "abstract": abstract_text,
                "year": year
            }
    except Exception as e:
        print(f"Error fetching {pmid}: {e}")
        return None

# -----------------------------------------------------------
# LLM EXTRACTION
# -----------------------------------------------------------
def extract_entities_with_llm(text):
    prompt = f"""Analyze the following medical text (PubMed abstract) and extract entities in JSON format.

TEXT:
{text}

RETURN ONLY A JSON OBJECT WITH THE FOLLOWING STRUCTURE (in English):
{{
  "diseases": ["disease name 1", ...],
  "symptoms": ["symptom 1", ...],
  "exams": ["exam 1", ...],
  "drugs": ["drug 1", ...]
}}
If a category is not found, leave the list empty []. Do not add any other text."""
    
    response = call_llm(prompt, max_tokens=512)
    try:
        # Καθαρισμός από πιθανά markdown tags
        clean_resp = response.replace("```json", "").replace("```", "").strip()
        # Find the first { and last } to handle cases where LLM adds text outside JSON
        start = clean_resp.find("{")
        end = clean_resp.rfind("}")
        if start != -1 and end != -1:
            clean_resp = clean_resp[start:end+1]
            
        return json.loads(clean_resp)
    except Exception as e:
        print(f"LLM Extraction failed or returned invalid JSON: {e}")
        # print(f"Raw response: {response}")
        return {"diseases": [], "symptoms": [], "exams": [], "drugs": []}

# -----------------------------------------------------------
# NEO4J STORAGE
# -----------------------------------------------------------
def save_to_neo4j(article_data, entities):
    driver = get_driver()
    with driver.session() as session:
        # Create Article Node
        session.run("""
            MERGE (a:PubMedArticle {pmid: $pmid})
            SET a.title = $title, a.year = $year, a.abstract = $abstract
        """, article_data)
        
        # Create Entities and Relationships
        # Diseases
        for d in entities.get("diseases", []):
            if not d: continue
            session.run("""
                MATCH (a:PubMedArticle {pmid: $pmid})
                MERGE (d:Disease {name: $name})
                MERGE (a)-[:SUPPORTS]->(d)
            """, {"pmid": article_data["pmid"], "name": d.lower().strip()})
            
        # Symptoms
        for s in entities.get("symptoms", []):
            if not s: continue
            session.run("""
                MATCH (a:PubMedArticle {pmid: $pmid})
                MERGE (s:Symptom {name: $name})
                MERGE (a)-[:MENTIONS]->(s)
            """, {"pmid": article_data["pmid"], "name": s.lower().strip()})
            
            # Link Symptoms to Diseases in this article
            for d in entities.get("diseases", []):
                if not d: continue
                session.run("""
                    MERGE (d:Disease {name: $dname})
                    MERGE (s:Symptom {name: $sname})
                    MERGE (d)-[:PRESENTS_WITH]->(s)
                """, {"dname": d.lower().strip(), "sname": s.lower().strip()})

        # Exams
        for e in entities.get("exams", []):
            if not e: continue
            session.run("""
                MATCH (a:PubMedArticle {pmid: $pmid})
                MERGE (ex:Exam {name: $name})
                MERGE (a)-[:MENTIONS]->(ex)
            """, {"pmid": article_data["pmid"], "name": e.lower().strip()})
            
            # Link Exams to Diseases
            for d in entities.get("diseases", []):
                if not d: continue
                session.run("""
                    MERGE (d:Disease {name: $dname})
                    MERGE (ex:Exam {name: $ename})
                    MERGE (d)-[:DIAGNOSED_BY]->(ex)
                """, {"dname": d.lower().strip(), "ename": e.lower().strip()})

        # Drugs
        for dr in entities.get("drugs", []):
            if not dr: continue
            session.run("""
                MATCH (a:PubMedArticle {pmid: $pmid})
                MERGE (drug:Drug {name: $name})
                MERGE (a)-[:MENTIONS]->(drug)
            """, {"pmid": article_data["pmid"], "name": dr.lower().strip()})
            
            # Link Drugs to Diseases
            for d in entities.get("diseases", []):
                if not d: continue
                session.run("""
                    MERGE (d:Disease {name: $dname})
                    MERGE (drug:Drug {name: $drname})
                    MERGE (d)-[:TREATED_BY]->(drug)
                """, {"dname": d.lower().strip(), "drname": dr.lower().strip()})

# -----------------------------------------------------------
# MAIN
# -----------------------------------------------------------
def main():
    for topic in CARDIOLOGY_TOPICS:
        print(f"\n[*] Searching PubMed for: {topic}")
        pmids = search_pubmed(topic, retmax=MAX_RESULTS_PER_TOPIC)
        print(f"[*] Found {len(pmids)} articles.")
        
        for i, pmid in enumerate(pmids):
            print(f"    [{i+1}/{len(pmids)}] Processing PMID: {pmid}...")
            article = fetch_abstract(pmid)
            if article and article["abstract"]:
                entities = extract_entities_with_llm(article["abstract"])
                save_to_neo4j(article, entities)
            time.sleep(1)

    print("\n[!] Process complete! Your Medical Knowledge Graph is massive now.")

if __name__ == "__main__":
    main()

if __name__ == "__main__":
    main()
