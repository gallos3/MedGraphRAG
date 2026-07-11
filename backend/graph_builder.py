"""
MedGraphRAG - Graph Builder Pipeline
Populates Neo4j with medical entities extracted from the FAISS corpus.

Phase 1: Fast keyword NER across all 22,621 passages
Phase 2: Regex extraction of ESC recommendation classes (Class I/IIa/IIb)

Run: python graph_builder.py
"""
import json
import re
import sys
from pathlib import Path
from collections import defaultdict
from typing import Dict, List, Set, Tuple

# ─────────────────────────────────────────────────────────────────────────────
# Setup
# ─────────────────────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).resolve().parent
CORPUS_PATH = BASE_DIR / "medical_corpus.jsonl"

from medical_entities import DISEASES, DRUGS, SYMPTOMS, EXAMS, GUIDELINE_SOURCE_MAP

# ─────────────────────────────────────────────────────────────────────────────
# Neo4j connection
# ─────────────────────────────────────────────────────────────────────────────
def get_neo4j_driver():
    try:
        from neo4j import GraphDatabase
        from config import NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD
        driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
        driver.verify_connectivity()
        print("[Neo4j] Connected successfully!")
        return driver
    except Exception as e:
        print(f"[Neo4j] Connection failed: {e}")
        sys.exit(1)

# ─────────────────────────────────────────────────────────────────────────────
# Phase 1: Fast Keyword NER
# ─────────────────────────────────────────────────────────────────────────────
def build_entity_index():
    """Build lookup sets from entity lists for fast matching."""
    return {
        "Disease": {e.lower() for e in DISEASES},
        "Drug": {e.lower() for e in DRUGS},
        "Symptom": {e.lower() for e in SYMPTOMS},
        "Exam": {e.lower() for e in EXAMS},
    }

def find_entities_in_text(text: str, entity_index: dict) -> Dict[str, Set[str]]:
    """Find all entity mentions in a passage."""
    found = {label: set() for label in entity_index}
    text_lower = text.lower()
    for label, terms in entity_index.items():
        for term in terms:
            # Use word boundary matching for short terms to avoid partial matches
            if len(term) <= 4:
                if re.search(r'\b' + re.escape(term) + r'\b', text_lower):
                    found[label].add(term)
            elif term in text_lower:
                found[label].add(term)
    return found

# ─────────────────────────────────────────────────────────────────────────────
# Phase 2: ESC Recommendation Extraction
# ─────────────────────────────────────────────────────────────────────────────
# ESC guidelines use highly standardized language we can exploit with regex
REC_PATTERNS = [
    # Class I: "is recommended", "should be"
    (r'([\w\s\-/]+?) (?:is|are) recommended for ([\w\s\-,/]+)', "I"),
    (r'([\w\s\-/]+?) should be (?:used|given|administered|considered|started|initiated) (?:in|for) ([\w\s\-,/]+)', "I"),
    # Class IIa: "should be considered"
    (r'([\w\s\-/]+?) should be considered (?:in|for) ([\w\s\-,/]+)', "IIa"),
    (r'([\w\s\-/]+?) is reasonable (?:in|for) ([\w\s\-,/]+)', "IIa"),
    # Class IIb: "may be considered"
    (r'([\w\s\-/]+?) may be considered (?:in|for) ([\w\s\-,/]+)', "IIb"),
    # Class III: "is not recommended", "should not"
    (r'([\w\s\-/]+?) is not recommended (?:in|for) ([\w\s\-,/]+)', "III"),
    (r'([\w\s\-/]+?) should not be (?:used|given|administered) (?:in|for) ([\w\s\-,/]+)', "III"),
]

def extract_recommendations(text: str, source: str, entity_index: dict) -> List[Dict]:
    """Extract Class I/II/III recommendations from ESC guideline text."""
    recs = []
    text_lower = text.lower()
    for pattern, rec_class in REC_PATTERNS:
        for match in re.finditer(pattern, text_lower):
            drug_candidate = match.group(1).strip()[-50:]  # last 50 chars (entity name)
            disease_candidate = match.group(2).strip()[:80]
            
            # Validate: drug_candidate must match a known drug
            matched_drug = None
            for drug in entity_index["Drug"]:
                if drug in drug_candidate:
                    matched_drug = drug
                    break
            
            # Validate: disease_candidate must match a known disease
            matched_disease = None
            for disease in entity_index["Disease"]:
                if disease in disease_candidate:
                    matched_disease = disease
                    break
            
            if matched_drug and matched_disease:
                recs.append({
                    "drug": matched_drug,
                    "disease": matched_disease,
                    "class": rec_class,
                    "source": source,
                })
    return recs

# ─────────────────────────────────────────────────────────────────────────────
# Neo4j Import
# ─────────────────────────────────────────────────────────────────────────────
def run_batch(driver, query, params_list):
    """Execute a Cypher query in batch."""
    with driver.session() as session:
        for params in params_list:
            session.run(query, **params)

def setup_constraints(driver):
    """Create uniqueness constraints for clean MERGE operations."""
    constraints = [
        "CREATE CONSTRAINT IF NOT EXISTS FOR (n:Disease) REQUIRE n.name IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR (n:Drug) REQUIRE n.name IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR (n:Symptom) REQUIRE n.name IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR (n:Exam) REQUIRE n.name IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR (n:Guideline) REQUIRE n.source IS UNIQUE",
        # Phase 3A: Educational and Structural constraints
        "CREATE CONSTRAINT IF NOT EXISTS FOR (n:Competency) REQUIRE n.competency_id IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR (n:LearningObjective) REQUIRE n.objective_id IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR (n:EvidenceAsset) REQUIRE n.asset_id IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR (n:Scenario) REQUIRE n.scenario_id IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR (n:ScenarioNode) REQUIRE n.node_id IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR (n:Framework) REQUIRE n.framework_id IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR (n:ScenarioPattern) REQUIRE n.pattern_id IS UNIQUE",
    ]
    with driver.session() as session:
        for c in constraints:
            session.run(c)
    print("[Neo4j] Constraints created.")

def insert_guideline_nodes(driver):
    """Create Guideline nodes for all known ESC sources."""
    with driver.session() as session:
        for source_id, title in GUIDELINE_SOURCE_MAP.items():
            session.run(
                "MERGE (g:Guideline {source: $source}) SET g.title = $title",
                source=source_id, title=title
            )
    print(f"[Neo4j] Inserted {len(GUIDELINE_SOURCE_MAP)} Guideline nodes.")

def insert_entities(driver, nodes_by_label: Dict[str, Set[str]]):
    """Batch insert all discovered entities."""
    total = 0
    with driver.session() as session:
        for label, names in nodes_by_label.items():
            for name in names:
                session.run(
                    f"MERGE (n:{label} {{name: $name}})",
                    name=name.title()
                )
                total += 1
    print(f"[Neo4j] Inserted {total} entity nodes.")

def insert_cooccurrence_rels(driver, cooccurrences: List[Tuple]):
    """Insert co-occurrence based relationships."""
    total = 0
    with driver.session() as session:
        for (label_a, name_a, label_b, name_b, source) in cooccurrences:
            # Determine relationship type
            if label_a == "Disease" and label_b == "Symptom":
                rel = "PRESENTS_WITH"
            elif label_a == "Disease" and label_b == "Drug":
                rel = "ASSOCIATED_WITH"
            elif label_a == "Disease" and label_b == "Exam":
                rel = "DIAGNOSED_BY"
            elif label_a == "Drug" and label_b == "Disease":
                rel = "ASSOCIATED_WITH"
            else:
                rel = "CO_OCCURS_WITH"
            try:
                session.run(
                    f"MATCH (a:{label_a} {{name: $name_a}}), (b:{label_b} {{name: $name_b}}) "
                    f"MERGE (a)-[r:{rel}]->(b) "
                    f"ON CREATE SET r.source = $source, r.count = 1 "
                    f"ON MATCH SET r.count = r.count + 1",
                    name_a=name_a.title(), name_b=name_b.title(), source=source
                )
                total += 1
            except Exception:
                pass
    print(f"[Neo4j] Inserted {total} co-occurrence relationships.")

def insert_recommendations(driver, recs: List[Dict]):
    """Insert Class I/IIa/IIb/III recommendation relationships."""
    total = 0
    with driver.session() as session:
        for rec in recs:
            try:
                session.run(
                    "MERGE (drug:Drug {name: $drug}) "
                    "MERGE (disease:Disease {name: $disease}) "
                    "MERGE (disease)-[r:TREATED_BY {class: $rec_class, source: $source}]->(drug) "
                    "ON CREATE SET r.count = 1 "
                    "ON MATCH SET r.count = r.count + 1",
                    drug=rec["drug"].title(),
                    disease=rec["disease"].title(),
                    rec_class=rec["class"],
                    source=rec["source"]
                )
                # Also link Guideline → Drug recommendation
                if rec["source"] in GUIDELINE_SOURCE_MAP:
                    session.run(
                        "MATCH (g:Guideline {source: $source}), (d:Drug {name: $drug}) "
                        "MERGE (g)-[:RECOMMENDS {class: $rec_class}]->(d)",
                        source=rec["source"], drug=rec["drug"].title(), rec_class=rec["class"]
                    )
                total += 1
            except Exception:
                pass
    print(f"[Neo4j] Inserted {total} recommendation (TREATED_BY) relationships.")

# ─────────────────────────────────────────────────────────────────────────────
# MAIN PIPELINE
# ─────────────────────────────────────────────────────────────────────────────
def main():
    print("="*60)
    print("  MedGraphRAG - Neo4j Graph Builder")
    print("  Building Knowledge Graph from ESC Guidelines...")
    print("="*60)
    
    # Connect
    driver = get_neo4j_driver()
    setup_constraints(driver)
    insert_guideline_nodes(driver)
    
    # Load corpus
    print(f"\n[Phase 1] Loading corpus from {CORPUS_PATH}...")
    passages = []
    with open(CORPUS_PATH, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    passages.append(json.loads(line))
                except Exception:
                    pass
    print(f"[Phase 1] Loaded {len(passages)} passages.")
    
    # Build entity index
    entity_index = build_entity_index()
    
    # Process all passages
    all_nodes: Dict[str, Set[str]] = {label: set() for label in entity_index}
    all_cooccurrences: List[Tuple] = []
    all_recommendations: List[Dict] = []
    
    print(f"[Phase 1] Scanning {len(passages)} passages for entities...")
    for i, passage in enumerate(passages):
        text = passage.get("text", "")
        source = passage.get("source", "unknown")
        if not text.strip():
            continue
        
        # Find entities
        found = find_entities_in_text(text, entity_index)
        for label, entities in found.items():
            all_nodes[label].update(entities)
        
        # Co-occurrence: any two entity types found in same passage
        found_lists = {k: list(v) for k, v in found.items() if v}
        labels = list(found_lists.keys())
        for li in range(len(labels)):
            for lj in range(li+1, len(labels)):
                la, lb = labels[li], labels[lj]
                for ea in found_lists[la][:3]:  # cap at 3 per label to avoid explosion
                    for eb in found_lists[lb][:3]:
                        all_cooccurrences.append((la, ea, lb, eb, source))
        
        # Progress
        if (i+1) % 2000 == 0:
            print(f"[Phase 1] Processed {i+1}/{len(passages)} passages...")
    
    print(f"\n[Phase 1] Entity Discovery Complete:")
    for label, names in all_nodes.items():
        print(f"  - {label}: {len(names)} unique entities")
    print(f"  - Co-occurrences: {len(all_cooccurrences)}")
    
    # Phase 2: ESC Recommendation Extraction
    print(f"\n[Phase 2] Extracting ESC recommendation classes...")
    for passage in passages:
        text = passage.get("text", "")
        source = passage.get("source", "unknown")
        if not text.strip():
            continue
        recs = extract_recommendations(text, source, entity_index)
        all_recommendations.extend(recs)
    
    print(f"[Phase 2] Found {len(all_recommendations)} recommendation statements.")
    
    # Insert everything into Neo4j
    print("\n[Neo4j] Importing entities and relationships...")
    insert_entities(driver, all_nodes)
    insert_cooccurrence_rels(driver, all_cooccurrences)
    insert_recommendations(driver, all_recommendations)
    
    # Final summary
    print("\n[Summary] Verifying Neo4j content...")
    with driver.session() as session:
        node_count = session.run("MATCH (n) RETURN count(n) as cnt").single()["cnt"]
        rel_count = session.run("MATCH ()-[r]->() RETURN count(r) as cnt").single()["cnt"]
    
    print(f"\n{'='*60}")
    print(f"  Graph Build Complete!")
    print(f"  Total Nodes:         {node_count:,}")
    print(f"  Total Relationships: {rel_count:,}")
    print(f"{'='*60}")
    driver.close()

if __name__ == "__main__":
    main()
