#!/usr/bin/env python3
"""
Export extractions joined with risks table to CSV filtered by model_name.
"""

import os
import sys
import pandas as pd
from sqlalchemy import create_engine
from dotenv import load_dotenv

load_dotenv()

def export_extractions(model_name=None, output_file=None):
    """Export extractions joined with risks to CSV"""
    
    db_url = os.getenv("DATABASE_URL")
    if not db_url:
        print("❌ DATABASE_URL not found in .env")
        return
    
    # Fix docker URL for local script
    db_url = db_url.replace("host.docker.internal", "localhost")
    
    engine = create_engine(db_url)
    
    # Build query - join extractions with risks, format IDs
    base_query = """
        SELECT 
            e.id,
            CONCAT('ART-', e.article_id) as article_id,
            CONCAT('RISK-', e.risk_id) as risk_id,
            e.created_at,
            r.risk_title,
            r.domains,
            r.description,
            r.attack_vector,
            r.observable_indicators,
            r.data_to_identify_risk,
            r.evidence_sources,
            r.intent,
            r.timing,
            r.risk_type_detected,
            r.primary_risk,
            r.secondary_risks,
            r.sector,
            r.industry,
            r.analysis_json,
            r.justification,
            r.total_accuracy_score,
            r.context_clarity_score,
            r.keyword_score,
            r.tagging_accuracy_score,
            r.evidence_strength_score,
            r.model_confidence_level,
            r.model_name
        FROM extractions e
        JOIN risks r ON e.risk_id = r.risk_id
    """
    
    if model_name:
        query = base_query + f" WHERE r.model_name = '{model_name}' ORDER BY e.id"
        default_filename = f"extractions_{model_name}.csv"
    else:
        query = base_query + " ORDER BY e.id"
        default_filename = "extractions_all.csv"
    
    output_file = output_file or default_filename
    
    print(f"📊 Exporting extractions with risk data...")
    if model_name:
        print(f"   Filter: model_name = {model_name}")
    print(f"   Output: {output_file}")
    
    # Load data
    df = pd.read_sql(query, engine)
    
    print(f"   Found: {len(df)} records")
    
    # Export to CSV
    df.to_csv(output_file, index=False)
    
    print(f"✅ Export complete: {output_file}")
    print(f"   Columns: {len(df.columns)}")
    print(f"   Rows: {len(df)}")

if __name__ == "__main__":
    model = sys.argv[1] if len(sys.argv) > 1 else None
    output = sys.argv[2] if len(sys.argv) > 2 else None
    
    export_extractions(model, output)
