# Pipeline Architecture -- AI Risk Intelligence Platform

This document explains the internal pipeline mechanics of the AI Risk Intelligence Platform: how content flows from ingestion to structured risk output. For setup, configuration, and quick start instructions, see [README.md](README.md).

**Core mission:** Crawl web content from multiple sources, extract structured AI risk signals using LLMs, validate against a JSON Schema, and store results for analysis with human-in-the-loop quality control.

---

## Table of Contents

1. [System Overview](#system-overview)
2. [Services](#services)
3. [Pipeline Stages](#pipeline-stages)
4. [Risk Schema Reference](#risk-schema-reference)
5. [AIID Pipeline Variant](#aiid-pipeline-variant)
6. [Data Model](#data-model)
7. [LLM Backend Configuration](#llm-backend-configuration)
8. [Error Handling & Resilience](#error-handling--resilience)
9. [Configuration Reference](#configuration-reference)

---

## System Overview

The platform runs as four Docker services that communicate through a shared PostgreSQL database. The worker pipeline includes 4 LLM agents and 5 cross-source validators — all feature-flagged off by default for safe rollout:

```
                         config/sources.yaml
                                |
                                v
                     +-------------------------+
                     |   Discovery Service     |    Every 15-30 min: parse RSS feeds.
                     |   (rss_discovery.py)    |    coverage_planner agent (optional)
                     |                         |    steers source selection toward
                     |                         |    under-represented domains.
                     +-------------------------+
                                |
                                v
+------------------+     +-----------+     +--------------------------------------------+
|   Web Service    | --> |   jobs    | <-- |              Worker Service                |
|   (main.py)      |     |   table   |     |             (job_worker.py)                |
|                  |     +-----------+     |                                            |
|  POST /ingest/*  |                       |  Polls every 1s. Per-job pipeline:         |
|  creates Article |     +-----------+     |  ┌────────────────────────────────────┐    |
|  + Job rows      | --> | articles  | <-- |  │ 1. triage_agent   skip non-AI?     │    |
+------------------+     |   table   |     |  │ 2. router_agent   pick specialist  │    |
        |                +-----------+     |  │ 3. extract_with_auto_chunking      │    |
        |                                  |  │    └─ bedrock_llm + 4 LLM tools    │    |
        |                                  |  │       (entities, OWASP lookup,     │    |
        |                                  |  │        evidence search, mark_unk)  │    |
        |                                  |  │ 4. stub-leak guard (Phase 0)       │    |
        |                                  |  │ 5. evidence verification           │    |
        |                                  |  │ 6. hallucination_guard             │    |
        |                                  |  │ 7. critic_agent (gated re-pass)    │    |
        |                                  |  │ 8. taxonomy normalize + tag        │    |
        |                                  |  │ 9. validators.aggregator           │    |
        |                                  |  │    ├─ AIID (GraphQL)               │    |
        |                                  |  │    ├─ MIT AI Risk Repo (local)     │    |
        |                                  |  │    ├─ MITRE ATLAS (local)          │    |
        |                                  |  │    ├─ NIST AI 600-1 (local)        │    |
        |                                  |  │    └─ OECD AIM (local)             │    |
        |                                  |  │ 10. review routing                 │    |
        |                                  |  └────────────────────────────────────┘    |
        |                                  |  Creates Risk + Extraction + Tag rows      |
        v                                  +--------------------------------------------+
+------------------+     +-----------+                       |
|  React Frontend  | <-- |   risks   |                       v
|  (Dashboard, UI) |     |   table   | <-- +-------------------------------------+
+------------------+     +-----------+     |        Human Review Queue           |
                                           |  (review_status='pending_review')   |
                                           |  ├─ feeds FeedbackSample (gold)     |
                                           |  └─ promoted samples become         |
                                           |     few-shot examples in next       |
                                           |     extraction (prompt_loader.py)   |
                                           +-------------------------------------+
```

---

## Services

### Web Service

- **Entry point:** `app/main.py` -- FastAPI application on port 8000
- **Role:** Serves REST API endpoints, handles ingestion requests, serves the React frontend
- **Startup:** Runs database migrations via `app/startup.py`
- **Key routes:** Ingestion (`/ingest/*`), Dashboard (`/dashboard/*`), Jobs (`/api/jobs`), Review (`/api/review/*`), Analytics (`/api/analytics/*`), Export, Admin, Health

### Worker Service

- **Entry point:** `app/workers/worker_service.py` which calls `job_worker()` in `app/workers/job_worker.py`
- **Role:** Processes pending jobs -- fetches content, runs LLM extraction, stores results
- **Behavior:** Polls `jobs` and `aiid_jobs` tables every 3 seconds for `status='pending'` rows. Regular jobs are checked first, then AIID jobs.
- **Startup:** Preloads the LLM model via `app/preload_model.py` before entering the polling loop
- **Memory:** 12GB limit / 6GB reserved (configurable in docker-compose), 2GB shared memory for PyTorch

### Discovery Service

- **Entry point:** `app/workers/discovery_service.py` which delegates to `auto_ingest_loop()` in `app/workers/rss_discovery.py`
- **Role:** Monitors RSS feeds and enqueues new articles for processing
- **Behavior:** Runs every 15 minutes (configurable via `AUTO_INGEST_INTERVAL_MIN`). Caps at 50 URLs per cycle (`AUTO_INGEST_MAX_PER_CYCLE`). Uses balanced selection across sources to avoid single-source dominance.
- **Source config:** Reads feeds from `config/sources.yaml` (categories: `news`, `research`, `standards_kb`)

---

## Pipeline Stages

### Stage 1: Content Ingestion

Content enters the system through two paths:

**API Ingestion** (synchronous, via `app/routes/ingest_routes.py`):

| Endpoint | Input | Handler |
|---|---|---|
| `POST /ingest/url` | URL string | `ingest_html()` in `app/ingestion/pipeline.py` |
| `POST /ingest/pdf` | PDF URL | `ingest_pdf()` in `app/ingestion/pipeline.py` |
| `POST /ingest/raw` | Raw text body | `ingest_raw_text()` in `app/ingestion/pipeline.py` |

URL ingestion includes SSRF prevention (`app/utils/fetch_utils.py`): hostnames are resolved and private/reserved/loopback IPs are rejected before any request is made.

**RSS Discovery** (automated, via `app/workers/rss_discovery.py`):

The discovery service parses RSS feeds using `feedparser`, normalizes URLs, filters out already-known or already-enqueued URLs, then creates `Job` rows directly with `status='pending'`. A round-robin balanced selection ensures no single feed dominates a cycle.

### Stage 2: Pre-filtering

Located in `app/ingestion/filters.py`. All filters are fast, deterministic, and do not call the LLM.

**Soft-404 Detection** (`looks_like_soft_404()`):
- Rejects HTTP status 404, 410, 451
- Regex-matches "not found" / "page removed" / "error 404" in the first 2000 chars of HTML
- Rejects pages with less than 500 bytes of extracted text

**AI-Relevance Classification** (`classify_ai_related()`):
- 7 include patterns (AI, LLM, machine learning, embedding, prompt injection, model weights, privacy in AI, etc.)
- 3 exclude patterns (sports, recipes/cooking/travel, stock photos/coupons)
- Decision: `(include_hits - exclude_hits) >= 2`
- Combines title, URL, and body text for classification

**Minimum Content Length:**
- HTML: handled by soft-404 check (500 bytes)
- PDF: 500 characters minimum
- Raw text: 200 characters minimum

Rejection raises `SkipIngest` (a non-fatal exception) with a reason string.

### Stage 3: Article Storage & Deduplication

**Direct ingestion path:** `app/ingestion/persist.py` creates Article rows after pre-filtering.

**Worker path:** `app/workers/job_worker.py` (`process_url_to_db()`, lines 70-218) performs two-layer deduplication:

1. **Content dedup:** SHA-256 hash is computed on the extracted text. If an Article with the same hash exists, the system reuses it.
2. **Model-aware dedup:** Even if the Article exists, the system checks whether the *current model* has already extracted it (queries `Risk` joined with `Extraction` filtering by `model_name`). This allows re-extraction with different models.

**Article model** (`app/models/article.py`): `id`, `url`, `title`, `raw_text`, `sha256`, `created_at`

### Stage 4: Job Queue

The job queue is a simple database-backed polling system with no external message broker. The worker polls every 1 second (`asyncio.sleep(1)` in `worker_service.py`).

**Job model** (`app/models/job.py`):

| Field | Description |
|---|---|
| `id` | Primary key |
| `url` | Target URL |
| `status` | `pending` → `running` → `done` / `error` / `skipped` |
| `tries` | Attempt counter |
| `last_error` | Error message from most recent failure |
| `kind` | `ingest`, `aiid`, or `reextract` |
| `source` | `manual` or `auto` |
| `batch` | Optional batch grouping |
| `aiid_context` | JSON metadata for AIID jobs |
| `created_at`, `updated_at`, `started_at`, `completed_at` | Timestamps |

**Status lifecycle:**

```
pending ──> running ──> done       (successful extraction)
                   ├──> skipped    (dedupe hit, fetch failed, stub fallback)
                   └──> error      (exception during processing)
```

Job creation is centralized in `app/job_factory.py`, which handles URL normalization and prevents duplicate active jobs (same URL or same AIID incident ID).

### Stage 5: LLM Extraction

Orchestrated by `extract_with_auto_chunking()` in `app/utils/extract_utils.py`.

**Short documents** (< 6000 characters): Single-pass extraction. The full text is sent to the LLM with the system prompt.

**Long documents** (>= 6000 characters): Text is tokenized into overlapping chunks:
- Max tokens per chunk: 1024
- Overlap: 100 tokens
- Chunking function: `tokenize_and_chunk()` using HuggingFace `AutoTokenizer`
- Each chunk is extracted independently
- Results are merged via `merge_extractions()` in `app/risk_processing/merge.py`

**System prompt** (`app/llm/system_prompt.txt`) instructs the LLM to:
1. Extract one primary AI risk from the article
2. Classify it using the 7-domain taxonomy
3. Generate detailed justification explaining decisions
4. Self-score accuracy on a 100-point rubric

**LLM backend selection** (environment variable toggles, checked in priority order):

| Priority | Toggle | Backend | Module |
|---|---|---|---|
| 1 | `USE_BEDROCK=true` | AWS Bedrock | `app/llm/bedrock_llm.py` |
| 2 | `USE_SAGEMAKER=true` | AWS SageMaker | `app/llm/sagemaker_llm.py` |
| 3 | `USE_OPENAI=true` | OpenAI API | `app/llm/openai_llm.py` |
| 4 | `USE_CISCO=true` | Cisco/HuggingFace | `app/llm/cisco_llm.py` |
| 5 | *(default)* | Local HuggingFace | `app/llm/local_llm.py` |

All backends implement the same `generate_json(text, schema)` interface.

### Stage 6: Schema Validation & Repair

Two-layer validation against `app/risk_schema.json` (AIRiskExtractionV5 schema):

**Layer 1 -- JSON Repair** (`app/llm/repair.py`, `_repair_against_schema()`):
- Fixes trailing commas, unbalanced braces
- Applies deterministic field-level repairs:
  - Missing/short fields get contextual defaults
  - `primary_risk` mapped to nearest valid enum via keyword matching
  - `secondary_risks` validated for consistency with `primary_risk` (e.g., Technical → Security Risk)
  - `domains` array coerced to single string (takes first element)
  - `self_assessment` scores get default values if missing
  - Control scores clamped to 0-1 range

**Layer 2 -- JSON Schema Validation** (`jsonschema.validate()`):
- Validates the repaired output against the full schema
- If validation still fails, repair is retried

**Fallback:** If all repair attempts fail, a minimal valid stub is generated (marked with `source="stub"`). The worker rejects stubs -- the job is marked as `skipped` rather than saving low-quality data.

### Stage 7: Quality Assurance

Located in `app/risk_quality.py`. Three post-extraction quality steps:

**Evidence Verification** (`verify_and_trim_evidence()`):
- Extracts keywords from `risk_title`, `description`, and `attack_vector`
- Slides a 420-character window across the source text, counting keyword hits
- Returns the best-matching evidence span and metadata

**Boilerplate Stripping** (`strip_boilerplate()`):
- Removes URL lines, bullet markers, academic metadata
- Collapses whitespace
- Truncates to 800 characters

**Field Enhancement** (`enhance_risk_fields()`):
- Fills in generic or placeholder fields (< 15 chars) with content inferred from the evidence snippet
- Improves `observable_indicators` and `data_to_identify_risk` using snippet keywords

### Stage 8: Risk Storage & Scoring

The Risk record stores 14 core fields from the extraction, 5 self-assessment quality scores, and two JSON blobs for analysis and justification.

**Risk model** (`app/models/risk.py`):

| Category | Fields |
|---|---|
| **Core risk** | `risk_title`, `domains`, `description`, `attack_vector`, `observable_indicators`, `data_to_identify_risk`, `evidence_sources`, `intent`, `timing`, `risk_type_detected`, `primary_risk`, `secondary_risks`, `sector`, `industry` |
| **Quality scores** | `total_accuracy_score` (0-100), `context_clarity_score` (0-45), `keyword_score` (0-20), `tagging_accuracy_score` (0-20), `evidence_strength_score` (0-15) |
| **LLM self-eval** | `model_confidence_level` (high/medium/low), `analysis_json`, `justification` |
| **Metadata** | `risk_id` (PK), `model_name`, `review_status`, `created_at` |

**Extraction model** (`app/models/extraction.py`): Join table linking `article_id` to `risk_id`. An article can have multiple risk extractions (from different models or re-extractions).

### Stage 9: Review Routing & Tag Mapping

**Review routing** (`app/utils/feedback_utils.py`, `needs_human_review()`):

A risk is routed to the human review queue (`review_status = 'pending_review'`) if **any** of:
- `total_accuracy_score` is `None`
- `total_accuracy_score < 60`
- `model_confidence_level == "low"`

Otherwise, the risk is auto-approved (`review_status = 'auto_approved'`).

**Tag mapping** (`app/schemas_helper.py`, `map_to_catalogs()`):
- Combines `risk_title`, `description`, `attack_vector`, and `secondary_risks` into a searchable text blob
- Scans for 20 keyword triggers mapped to OWASP LLM Top 10 IDs:

| Keywords | OWASP ID |
|---|---|
| injection, inject, prompt | OWASP-LLM-01 |
| leak, exfiltration, privacy, sensitive | OWASP-LLM-02 |
| poison, training | OWASP-LLM-03 |
| dos, denial | OWASP-LLM-04 |
| output, bias, fair | OWASP-LLM-05 |
| supply, vendor | OWASP-LLM-06 |
| plugin | OWASP-LLM-07 |
| excessive | OWASP-LLM-08 |
| overreliance | OWASP-LLM-09 |
| model theft | OWASP-LLM-10 |

Falls back to `OWASP-LLM-GENERAL` if no keyword matches.

### Stage 10: Human Review

The human-in-the-loop review workflow is exposed via `app/routes/review_routes.py`:

**Queue management:**
- `GET /api/review/pending` -- lists risks with `review_status='pending_review'`, ordered by lowest score first
- `GET /api/review/pending/count` -- returns queue size

**Verdict submission:**
- `POST /api/review/{risk_id}/verdict` -- accepts `approved`, `rejected`, or `corrected`
- On correction, applies field-level changes (risk_title, primary_risk, secondary_risks, domains, description)

**Feedback pipeline** (`app/utils/feedback_utils.py`):
- Creates anonymized `FeedbackSample` records (no article IDs, no URLs -- privacy by design)
- Samples are quality-tiered:
  - **Gold:** approved verdict + LLM score >= 70 + snippet >= 80 chars
  - **Silver:** corrected verdict + LLM score >= 50 + snippet >= 50 chars
  - **Bronze:** everything else (stored but not used in prompting without manual curation)
- Promoted gold samples can be injected into future LLM prompts as few-shot examples via `format_few_shot_block()`

**Prompt versioning:**
- `POST /api/review/prompt-versions` saves and activates new system prompt versions, enabling A/B testing of extraction quality
- Active version is loaded by `app/utils/prompt_loader.py` (60s TTL cache, invalidated on version activation)
- `bedrock_llm.generate_json()` calls `prompt_loader.get_active_prompt()` instead of reading `system_prompt.txt` directly

---

## Agentic Pipeline (Phases 0-7)

The default extraction path is augmented by 4 LLM agents and several deterministic guards. All agents are **feature-flagged off by default** so the pipeline behaves identically to the pre-agentic version until each flag is enabled.

### Stub Leak Guard (Phase 0) — always on

**Problem:** `bedrock_llm._create_fallback_object()` returned objects with `risk_title="Failed Risk Extraction"` on Bedrock errors. The worker's stub rejection only fired in the single-pass path; the chunked path returned `source="chunked"` even when individual chunks fell back to stubs, leaking 1,072 garbage rows into production.

**Fix:**
- `bedrock_llm.py` tags the fallback object with `_source = "stub"` marker
- `extract_utils._is_stub_object()` detects stubs via marker OR known stub titles
- Both single-pass and chunked paths now return `("stub", "stub")` correctly
- One-time cleanup script: `app/admin_tools/cleanup_stubs.py`

### Triage Agent (Phase 2) — `TRIAGE_ENABLED`

**Path:** `app/agents/triage_agent.py`

Skips non-AI-risk content BEFORE the expensive extraction call (Kubernetes posts, marketing pages, sports news that slipped through pre-filtering).

**Decision logic:**
1. Cheap deterministic regex check (free) — handles ~50-60% of cases
2. Ambiguous content → 1 cheap Haiku call (~$0.0001) for classification

**Cost effect:** Net negative — the triage call pays for itself many times over by skipping articles that would otherwise produce stub-fallback rows.

### Router Agent + Specialist Prompts (Phase 5) — `ROUTER_ENABLED`

**Paths:** `app/agents/router_agent.py`, `app/llm/prompts/specialists/*.txt`

Picks one of 5 content-class-specific extractor prompts:

| Specialist file | Triggers on |
|---|---|
| `news_incident.txt` | News domains, narrative content |
| `research_paper.txt` | arxiv, ACM, IEEE |
| `policy_document.txt` | gov, EU, NIST, ISO |
| `vulnerability_advisory.txt` | CVE entries, vendor advisories |
| `bias_fairness.txt` | Discrimination/fairness keyword cluster |

**Routing:** Free domain-based (vulnerability > research > policy priority order) → free keyword-based (CVE patterns, bias keywords) → LLM fallback for ambiguous cases.

**Effect:** Specialist prompts are tuned with anti-patterns specific to their content class — fixes the taxonomy collapse where 65% of risks defaulted to one category and 59% of OWASP tags defaulted to GENERAL.

### Tool-Use Mode (Phase 3) — `ENABLE_TOOL_USE`

**Path:** `app/llm/bedrock_llm._tool_use_loop()`, `app/llm/tools/`

Replaces the LLM's hallucinated guesses with a multi-turn Anthropic Messages API tool-use conversation. The model can call 4 grounding tools:

| Tool | Implementation | Replaces |
|---|---|---|
| `extract_named_entities` | spaCy with regex fallback | LLM guessing Actor/Asset |
| `lookup_owasp_id` | Catalog-driven from `owasp_llm_top10.json` | Hardcoded `OWASP_MAP` |
| `search_evidence` | Dependency-free BM25 over sentence chunks | Sliding 420-char window |
| `mark_field_unknown` | Records refusal | Forces honest "unknown" instead of hallucinated value |

The orchestrator loops until the model produces a final text response (no `tool_use` content blocks), capped at 6 iterations. Fields the model marked unknown are nulled out in the final risk and the row is routed to human review.

### Hallucination Guard (Phase 1) — always on

**Path:** `app/quality/hallucination_guard.py`

Detects template / boilerplate hallucinations by tracking a 200-extraction rolling cache of field-value hashes. When the same `description`, `attack_vector`, `observable_indicators`, `data_to_identify_risk`, or `evidence_sources` value appears ≥3 times, the field is blanked and the risk is routed to human review.

This was added after observing the same severity rationale verbatim across 4+ rows in `data/risks-20260412-004617.xlsx` ("The AI system is being used for critical decision-making processes... The system has been operational for several years..."). Zero LLM cost — pure in-memory hashing.

### Critic Agent (Phase 4) — `CRITIC_ENABLED`

**Path:** `app/agents/critic_agent.py`

Gated single-pass quality re-check that triggers ONLY when the extraction is weak:
- `total_accuracy_score < 60` OR `confidence_level == "low"`
- Hallucination guard blanked any fields
- Tool-use captured `mark_field_unknown` calls
- Required narrative fields are blank/short

The critic produces specific FIX SUGGESTIONS with evidence spans (not a full re-extraction). Only fixes that include an `evidence_span` are applied — others are logged but discarded. The critic can also return `drop: true` to discard the whole extraction.

**Cost optimization:** Uses Anthropic prompt caching (`cache_control: {type: "ephemeral"}`) on the system prompt block — 90% input token discount on repeated calls.

### Coverage Planner (Phase 6) — `COVERAGE_PLANNER_ENABLED`

**Path:** `app/agents/coverage_planner.py`

Runs ONCE per discovery cycle. Queries the 7-day domain distribution from the `risks` table, identifies under-represented domains (>5pp below the 14.3% target), and asks Bedrock Haiku to pick 5 sources to prioritize this cycle.

The result is wired into `rss_discovery._balanced_selection()` — prioritized sources go to the front of the round-robin so they get the largest share of the per-cycle cap.

**Cost:** ~$1.50/month at 30-min cycle interval.

### Few-Shot Prompt Augmentation (Phase 7) — `ENABLE_FEW_SHOT`

**Path:** `app/utils/prompt_loader.get_few_shot_block()`

Queries gold-tier in-use `FeedbackSample` records (promoted by curators) and renders them via `format_few_shot_block()`. The block is injected into the user prompt between the schema and the article text in `bedrock_llm.generate_json()`.

This wires the previously-dormant feedback infrastructure into the live extraction pipeline. Curators promote samples via `POST /api/review/samples/{id}/promote`; the next extraction cycle picks them up after the 5-minute few-shot cache expires.

---

## Validation Layer (Phases V.1-V.6)

After extraction, before persistence, the worker calls `app/validators/aggregator.validate_all()` which runs each enabled validator and returns aggregated tag suggestions plus a cross-source agreement score. Each validator is feature-flagged independently. Cost: $0 for V.2-V.5 (local lookups), $0 for V.1 with caching.

### V.1: AIID Cross-Reference — `AIID_VALIDATION_ENABLED`

**Path:** `app/validators/aiid_validator.py`
**Source:** [AI Incident Database](https://incidentdatabase.ai/) GraphQL API at `/api/graphql`

For each risk, queries AIID for similar incidents using salient keywords. If similarity ≥ 0.20 (Jaccard), tags as `aiid_known_incident:<id>`. If no match, flags as `aiid_novel` and routes to human review (novel risks have the highest editorial value). 24-hour TTL cache so we don't hammer the AIID API.

### V.2: MIT AI Risk Repository — `MIT_VALIDATION_ENABLED`

**Path:** `app/validators/mit_validator.py`, `app/catalogs/mit_airisk_v4.json`
**Source:** [MIT AI Risk Repository v4](https://airisk.mit.edu/) — 1,725 risks across 7 domains and 25 subdomains

Maps each risk to the closest MIT subdomain via keyword-overlap scoring with multi-word matching. Adds `mit_airisk:<subdomain_id>` tag (e.g., `mit_airisk:1.1`). Detects taxonomy drift — when our `risk.domains` field disagrees with MIT's nearest match, flags as `mit_domain_drift` for review.

### V.3: MITRE ATLAS — `ATLAS_VALIDATION_ENABLED`

**Path:** `app/validators/atlas_validator.py`, `app/catalogs/atlas_v5_4_0.json`
**Source:** [MITRE ATLAS v5.4.0](https://github.com/mitre-atlas/atlas-data) — 16 tactics + 84+ techniques

Only runs on Technical/Security risks (perf optimization). Maps `attack_vector` text to ATLAS technique IDs via keyword matching. Catalog includes the 2026 additions: `AML.T0072` (Publish Poisoned AI Agent Tool) and `AML.T0073` (Escape to Host). Adds `mitre_atlas:<technique-id>` tags.

### V.4: NIST AI 600-1 GenAI Profile — `NIST_VALIDATION_ENABLED`

**Path:** `app/validators/nist_validator.py`, `app/catalogs/nist_ai_600_1.json`
**Source:** [NIST AI 600-1](https://www.nist.gov/itl/ai-risk-management-framework) — 12 GenAI-specific risk categories

Only runs on risks involving generative AI (detected via keyword check for "LLM", "GPT", "diffusion", etc.). Maps to the closest NIST GenAI category via specificity-weighted keyword scoring. Adds `nist_genai:<category_id>` tags (e.g., `nist_genai:CONFAB`, `nist_genai:INFO_SECURITY`).

### V.5: OECD AI Incidents Monitor — `OECD_VALIDATION_ENABLED`

**Path:** `app/validators/oecd_validator.py`, `app/catalogs/oecd_aim_taxonomy.json`
**Source:** [OECD AIM](https://oecd.ai/en/incidents) — formal incident vs hazard taxonomy with 4 harm categories

Rule-based classifier (no LLM):
1. Decides incident (actual harm — past-tense indicators) vs hazard (potential harm — modal indicators)
2. Maps to one of 4 harm categories (a/b/c/d) via keyword matching

Adds `oecd_aim_type:<incident|hazard>` and `oecd_harm_category:<a|b|c|d>` tags.

### V.6: OWASP LLM Top 10 — always on

**Path:** `app/schemas_helper.py`, `app/catalogs/owasp_llm_top10.json`

The original catalog had only 5 of 10 entries with 20 hardcoded keywords; 59% of OWASP tags defaulted to GENERAL. The catalog is now complete (all 10 entries with rich keyword lists) and `map_to_catalogs()` builds its keyword index dynamically from the catalog file rather than from a hardcoded map.

### Aggregator output

`validators.aggregator.validate_all(risk)` returns:

```python
{
  "aiid": {"matched": bool, "incident_id": int, "similarity": float, "novelty_flag": bool},
  "mit":  {"matched": bool, "subdomain_id": str, "domain_disagreement": bool, ...},
  "mitre_atlas": {"matched": bool, "techniques": [...], "tactic_ids": [...]},
  "nist_genai": {"matched": bool, "category_id": str, ...},
  "oecd": {"matched": bool, "type": "incident|hazard", "primary_category": "a|b|c|d", ...},
  "_summary": {"validators_run": int, "agreement_count": int, "high_confidence": bool},
  "tags": [{"namespace": "mit_airisk", "name": "1.1"}, ...]
}
```

If 3+ validators independently agree, the risk gets a `validation:high_confidence` tag.

---

## Risk Schema Reference

The extraction schema (`app/risk_schema.json`, version AIRiskExtractionV5) defines the contract between the LLM and the pipeline. Four top-level objects are required: `risk`, `controls`, `analysis`, `justification`.

### Domain Taxonomy (7 categories)

| ID | Domain | Example Keywords |
|---|---|---|
| 1 | Discrimination & Toxicity | bias, discrimination, toxic, racist, stereotypes |
| 2 | Privacy & Security | privacy, data breach, PII, vulnerability, exploit |
| 3 | Misinformation | hallucination, deepfake, misinformation, fabricated |
| 4 | Malicious Actors | fraud, cyberattack, weapons, surveillance, criminal |
| 5 | Human-Computer Interaction | overreliance, automation bias, loss of agency |
| 6 | Socioeconomic & Environmental | inequality, job loss, environmental harm |
| 7 | AI System Safety, Failures, & Limitations | system failure, transparency, robustness |

### Risk Categories

**Primary (3):** Technical Risks, Operational Risks, Business Risks

**Secondary (11, must align with primary):**

| Primary | Secondary Options |
|---|---|
| Technical | Security Risk, Privacy Risk, Technical/Performance Risk, Data Risk |
| Operational | Compliance/Regulatory Risk, Legal/Liability Risk, Third-Party/Vendor Risk |
| Business | Business/Financial Risk, Reputational Risk, Ethical Risk, Strategic Risk |

### Self-Assessment Scoring Rubric (100 points)

| Component | Max Points | Scoring Guide |
|---|---|---|
| **Context Clarity** | 45 | 40-45: perfect match; 30-39: good; 20-29: fair; 0-19: poor |
| **Keyword Matching** | 20 | 18-20: 5+ matches; 14-17: 3-4; 10-13: 1-2; 0-9: none |
| **Tagging Accuracy** | 20 | 18-20: all 3 tags correct; 14-17: 2/3; 10-13: 1/3; 0-9: misaligned |
| **Evidence Strength** | 15 | Directness (0-5) + Specificity (0-5) + Taxonomy Alignment (0-5) |

**Confidence levels:** `high` (>= 85), `medium` (>= 70), `low` (< 70)

### Controls

Array of mitigation controls, each with: `control_ref` (framework reference), `name`, `why` (rationale), `score` (relevance 0.0-1.0).

### Analysis & Justification

- **Analysis:** Risk-specific reasoning -- `risk_identified`, `article_context`, `alignment_reasoning`
- **Justification:** Self-evaluation -- `decision_rationale`, `taxonomy_mapping` (with evidence excerpts and keyword matches for each classification), `evidence_breakdown` (per-field strength/specificity/alignment), `self_assessment` (the 100-point rubric scores)

---

## AIID Pipeline Variant

The AI Incident Database (AIID) pipeline processes historical AI incident reports. It uses a separate `AIIDJob` model (`app/models/aiid_job.py`) with an `aiid_context` JSON field containing:

| Field | Description |
|---|---|
| `Article_URL` | Source URL of the incident report |
| `Article_Title` | Report title |
| `aiid_incident_description` | AIID incident summary |
| `aiid_report_text` | Full report text |
| `Evidence_Snippet` | Key evidence excerpt |
| `aiid_incident_id` | AIID incident identifier |

**Processing** (`process_aiid_job()` in `app/workers/job_worker.py`):
- Source text comes from the `aiid_context` JSON rather than a fetched URL
- Otherwise follows the same pipeline: `extract_with_auto_chunking()` → schema validation → evidence verification → risk storage
- Gets additional tags: `source:aiid` and `aiid_incident:<id>`

---

## Data Model

### Entity Relationships

```
Article 1 ──* Extraction *── 1 Risk
                                 |
                          Risk *──* Tag
                                 |
                          Risk 1 ──* Control
                                 |
                          Risk 1 ──* RiskReview ──> FeedbackSample
```

### Tables

| Model | File | Key Fields | Purpose |
|---|---|---|---|
| **Article** | `app/models/article.py` | id, url, title, raw_text, sha256 | Ingested source documents |
| **Job** | `app/models/job.py` | id, url, status, kind, tries, aiid_context | Processing queue |
| **AIIDJob** | `app/models/aiid_job.py` | id, url, status, kind, model_name, aiid_context | AIID-specific job queue |
| **Risk** | `app/models/risk.py` | risk_id, 14 risk fields, 5 scores, analysis_json, justification | Extracted risk records |
| **Extraction** | `app/models/extraction.py` | id, article_id, risk_id | Article-to-Risk join table |
| **Tag** | `app/models/tag.py` | id, name, namespace | Risk classification tags |
| **Control** | `app/models/control.py` | id, extraction_id, control_ref, name, why, score | Mitigation controls |
| **RiskReview** | `app/models/risk_review.py` | id, risk_id, reviewer_id, verdict, corrections | Human review verdicts |
| **FeedbackSample** | `app/models/feedback_sample.py` | id, source_text_snippet, llm_output_json, verified_output_json, quality_tier | Anonymized training data |
| **PromptVersion** | `app/models/prompt_version.py` | id, prompt_text, version, active | System prompt history |

Associations: `risk_tags` (Risk ↔ Tag many-to-many) and `extraction_tags` (Extraction ↔ Tag) are defined in `app/models/associations.py`.

---

## LLM Backend Configuration

Only one backend is active at a time. Selection is based on environment variables, checked in priority order:

| Priority | Toggle Env Var | Backend | Module | Model Env Var |
|---|---|---|---|---|
| 1 | `USE_BEDROCK=true` | AWS Bedrock | `app/llm/bedrock_llm.py` | `BEDROCK_MODEL` |
| 2 | `USE_SAGEMAKER=true` | AWS SageMaker | `app/llm/sagemaker_llm.py` | `SAGEMAKER_MODEL_NAME` |
| 3 | `USE_OPENAI=true` | OpenAI API | `app/llm/openai_llm.py` | `OPENAI_MODEL` |
| 4 | `USE_CISCO=true` | Cisco/HuggingFace | `app/llm/cisco_llm.py` | `CISCO_MODEL_NAME` |
| 5 | *(default)* | Local HuggingFace | `app/llm/local_llm.py` | `LOCAL_MODEL_ID` |

All backends implement the same `generate_json(text, schema)` interface, returning a parsed JSON object. The `get_current_model_name()` function in `app/utils/extract_utils.py` returns the active model's name for tracking in Risk records.

---

## Error Handling & Resilience

**Stub rejection:** If the LLM extraction fails entirely, a minimal valid stub is generated (marked `source="stub"`). The worker detects this and marks the job as `skipped` rather than persisting low-quality data.

**Job error tracking:** The `tries` counter increments on each attempt. Failed jobs get `status="error"` with `last_error` containing the exception message. Jobs can be retried via `POST /api/jobs/{id}/retry`.

**JSON repair pipeline:** Multiple repair layers handle malformed LLM output:
1. Trailing comma removal and brace balancing
2. Schema-aware field repair (enum normalization, default values)
3. Re-validation after repair
4. Stub fallback as last resort

**SSRF prevention:** `validate_url()` in `app/utils/fetch_utils.py` resolves hostnames and rejects requests to private, reserved, and loopback IP addresses.

**Graceful shutdown:** Both worker and discovery services handle SIGTERM/SIGINT signals for clean container stops.

**Deduplication guards:** Content hashing (SHA-256) + model-aware extraction tracking prevent duplicate processing at multiple levels.

---

## Configuration Reference

Key environment variables that affect pipeline behavior:

| Variable | Default | Description |
|---|---|---|
| `DATABASE_URL` | *(required)* | PostgreSQL connection string |
| `LOCAL_MODEL_ID` | `Qwen/Qwen2.5-1.5B-Instruct` | Local HuggingFace model |
| `USE_BEDROCK` | `false` | Enable AWS Bedrock backend |
| `USE_SAGEMAKER` | `false` | Enable AWS SageMaker backend |
| `USE_OPENAI` | `false` | Enable OpenAI API backend |
| `USE_CISCO` | `false` | Enable Cisco/HF backend |
| `FORCE_CPU` | `false` | Force CPU-only inference |
| `AUTO_INGEST_INTERVAL_MIN` | `15` | Discovery cycle interval (minutes) |
| `AUTO_INGEST_MAX_PER_CYCLE` | `50` | Max URLs queued per discovery cycle |
| `HF_TOKEN` | *(optional)* | HuggingFace token for gated models |
| `MODEL_CACHE_DIR` | `/app/llm_models` | Local model cache directory |
| `CORS_ORIGINS` | `http://localhost:5173,http://localhost:8000` | Allowed frontend origins |

**Agentic pipeline feature flags** (all default `false` for safe rollout):

| Variable | Phase | Effect |
|---|---|---|
| `TRIAGE_ENABLED` | 2 | Run triage agent before extraction |
| `ROUTER_ENABLED` | 5 | Pick a content-class specialist prompt |
| `CRITIC_ENABLED` | 4 | Run critic agent on weak extractions |
| `COVERAGE_PLANNER_ENABLED` | 6 | Steer source selection toward under-covered domains |
| `ENABLE_TOOL_USE` | 3 | Enable Anthropic tool-use mode in `bedrock_llm.py` |
| `ENABLE_FEW_SHOT` | 7 | Inject gold-tier samples into LLM prompts |
| `AIID_VALIDATION_ENABLED` | V.1 | Cross-reference against AI Incident Database |
| `MIT_VALIDATION_ENABLED` | V.2 | Map to MIT AI Risk Repository taxonomy |
| `ATLAS_VALIDATION_ENABLED` | V.3 | Map to MITRE ATLAS techniques |
| `NIST_VALIDATION_ENABLED` | V.4 | Map to NIST AI 600-1 GenAI categories |
| `OECD_VALIDATION_ENABLED` | V.5 | OECD AIM harm classification |

**Cache TTLs:**
- `PROMPT_CACHE_TTL_SEC=60` — active PromptVersion lookup
- `FEW_SHOT_CACHE_TTL_SEC=300` — gold-tier samples lookup
- `AIID_CACHE_TTL_SEC=86400` — AIID GraphQL responses (24h)

Review routing thresholds are defined in `app/utils/feedback_utils.py`:
- `REVIEW_SCORE_THRESHOLD = 60` -- risks scoring below this require human review
- `REVIEW_CONFIDENCE_FLAGS = {"low"}` -- confidence levels that trigger review

Risks are also routed to review when ANY of:
- Hallucination guard blanked any narrative fields
- Tool-use loop captured `mark_field_unknown` calls
- AIID validator flagged the risk as `aiid_novel`

---

## Key File Reference

| Pipeline Stage | Primary File(s) |
|---|---|
| API ingestion endpoints | `app/routes/ingest_routes.py` |
| Ingestion orchestration | `app/ingestion/pipeline.py` |
| Pre-filtering (AI relevance, soft-404) | `app/ingestion/filters.py` |
| Text extraction (HTML, PDF, raw) | `app/ingestion/extract_text.py` |
| Article persistence | `app/ingestion/persist.py` |
| URL/PDF fetching + SSRF prevention | `app/utils/fetch_utils.py` |
| Job creation + dedup | `app/job_factory.py` |
| Worker loop + job processing | `app/workers/job_worker.py` |
| Worker daemon | `app/workers/worker_service.py` |
| RSS discovery + auto-ingest | `app/workers/rss_discovery.py` |
| Discovery daemon | `app/workers/discovery_service.py` |
| LLM extraction + chunking | `app/utils/extract_utils.py` |
| LLM system prompt (static fallback) | `app/llm/system_prompt.txt` |
| Active prompt loader (TTL-cached) | `app/utils/prompt_loader.py` |
| Bedrock LLM client + tool-use loop | `app/llm/bedrock_llm.py` |
| 4 LLM tools (entities, OWASP, BM25, mark unknown) | `app/llm/tools/` |
| 5 specialist extractor prompts | `app/llm/prompts/specialists/` |
| JSON schema repair + taxonomy normalizer | `app/llm/repair.py` |
| Risk extraction schema | `app/risk_schema.json` |
| Evidence verification + quality | `app/risk_quality.py` |
| Hallucination guard (rolling-cache duplicate detector) | `app/quality/hallucination_guard.py` |
| OWASP tag mapping (catalog-driven) | `app/schemas_helper.py` |
| OWASP / MIT / MITRE ATLAS / NIST / OECD catalogs | `app/catalogs/` |
| Review routing + feedback | `app/utils/feedback_utils.py` |
| Human review endpoints | `app/routes/review_routes.py` |
| Database models (incl. RiskReview, FeedbackSample, PromptVersion) | `app/models/` |
| Source feed configuration | `config/sources.yaml` |
| **Agentic pipeline** | |
| Triage agent (skip non-AI articles) | `app/agents/triage_agent.py` |
| Router agent (pick specialist prompt) | `app/agents/router_agent.py` |
| Critic agent (weak-extraction re-pass) | `app/agents/critic_agent.py` |
| Coverage planner (steer discovery) | `app/agents/coverage_planner.py` |
| **Validation layer** | |
| AIID GraphQL cross-reference | `app/validators/aiid_validator.py` |
| MIT AI Risk Repository mapper | `app/validators/mit_validator.py` |
| MITRE ATLAS technique mapper | `app/validators/atlas_validator.py` |
| NIST AI 600-1 GenAI category mapper | `app/validators/nist_validator.py` |
| OECD AIM incident/hazard classifier | `app/validators/oecd_validator.py` |
| Validator aggregator (combines results, computes agreement) | `app/validators/aggregator.py` |
| **Admin tools** | |
| Stub-row cleanup script | `app/admin_tools/cleanup_stubs.py` |

---

*See also: [README.md](README.md) for setup and configuration, [RISK_TAXONOMY.md](RISK_TAXONOMY.md) for the risk taxonomy reference, [aws-deployment.md](aws-deployment.md) for AWS deployment guide.*
