
-- Core relational schema for MVP
CREATE TABLE IF NOT EXISTS documents (
  id TEXT PRIMARY KEY,
  url TEXT UNIQUE,
  source TEXT,
  title TEXT,
  published_at TIMESTAMP NULL,
  authors TEXT,
  lang TEXT DEFAULT 'en',
  raw_path TEXT,
  clean_text TEXT,
  content_hash TEXT,
  canonical_url TEXT,
  tags TEXT
);

CREATE TABLE IF NOT EXISTS chunks (
  id TEXT PRIMARY KEY,
  document_id TEXT REFERENCES documents(id) ON DELETE CASCADE,
  order_idx INTEGER,
  text TEXT,
  char_start INTEGER,
  char_end INTEGER,
  token_count INTEGER,
  embedding TEXT -- store externally or as JSON; replace with pgvector in prod
);

CREATE TABLE IF NOT EXISTS extracted_risks (
  id TEXT PRIMARY KEY,
  document_id TEXT REFERENCES documents(id) ON DELETE CASCADE,
  chunk_id TEXT REFERENCES chunks(id) ON DELETE SET NULL,
  span_start INTEGER,
  span_end INTEGER,
  text TEXT,
  taxonomy_label TEXT,
  actor TEXT,
  asset TEXT,
  capability TEXT,
  harm TEXT,
  preconditions TEXT,
  severity INTEGER CHECK (severity BETWEEN 1 AND 5),
  likelihood INTEGER CHECK (likelihood BETWEEN 1 AND 5),
  novelty_score REAL DEFAULT 0.0,
  extractor_version TEXT,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS controls (
  id TEXT PRIMARY KEY,
  framework TEXT,
  control_id TEXT,
  name TEXT,
  description TEXT,
  embedding TEXT
);

CREATE TABLE IF NOT EXISTS risk_control_links (
  risk_id TEXT REFERENCES extracted_risks(id) ON DELETE CASCADE,
  control_id TEXT REFERENCES controls(id) ON DELETE CASCADE,
  rationale TEXT,
  rank_score REAL,
  mapper_version TEXT,
  evidence_chunk_id TEXT REFERENCES chunks(id) ON DELETE SET NULL,
  PRIMARY KEY (risk_id, control_id)
);

CREATE TABLE IF NOT EXISTS runs (
  run_id TEXT PRIMARY KEY,
  stage TEXT,
  prompt_version TEXT,
  model TEXT,
  started_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  finished_at TIMESTAMP NULL,
  tokens_in INTEGER DEFAULT 0,
  tokens_out INTEGER DEFAULT 0,
  cost_est REAL DEFAULT 0.0,
  status TEXT,
  error TEXT
);
