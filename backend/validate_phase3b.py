import sys
import os
import json

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from simulation.constraint_assembler import ConstraintAssembler
from database import get_driver

def validate():
    print("=== Phase 3B Validation: Constraint Assembly ===")
    
    # 1. Seed some dummy evidence and patterns just to ensure output isn't entirely empty
    driver = get_driver()
    if driver:
        with driver.session() as session:
            # Seed Evidence Asset and DEPICTS relation
            session.run("""
                MERGE (d:Disease {name: 'STEMI'})
                MERGE (a:EvidenceAsset {asset_id: 'asset_stemi_ecg_v1'})
                SET a.type = 'ECG', a.description = 'Classic anterior STEMI showing ST elevation in V1-V4'
                MERGE (a)-[:DEPICTS]->(d)
                
                // Link to objective
                MERGE (lo:LearningObjective {objective_id: 'mk_1_1'})
                MERGE (lo)-[:ASSESSED_BY]->(a)
                
                // Seed ScenarioPattern
                MERGE (p:ScenarioPattern {pattern_id: 'pat_branch_1'})
                SET p.name = 'Standard Clinical Funnel', p.motif_type = 'funnel', p.complexity = 'medium'
            """)
    
    print("\nRunning Constraint Assembler for STEMI...\n")
    assembler = ConstraintAssembler(
        disease_name="STEMI",
        competency_id="mk_1",
        difficulty="advanced"
    )
    
    package = assembler.assemble()
    
    # Output the structured package
    print(json.dumps(package, indent=2, ensure_ascii=False))

if __name__ == "__main__":
    validate()
