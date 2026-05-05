# AI Risk Intelligence Platform

A full-stack application for **crawling, extracting, and analyzing structured AI risk signals** from web content using LLMs and schema-validated extraction.

Content (URLs, PDFs, raw text, RSS feeds) is ingested into a job queue, processed by a multi-agent LLM pipeline (triage → routing → extraction → hallucination guard → critic), validated against a 7-domain risk taxonomy, and cross-checked against external catalogs (AIID, MIT, ATLAS, NIST, OECD). Results are stored in PostgreSQL and surfaced through a FastAPI backend and a React/Vite dashboard.

---

## Architecture Overview

### Backend (FastAPI + Python 3.11)
- **Ingestion**: URL, PDF, and raw-text intake pipelines (`app/ingestion/`)
- **Job queue**: Work items persisted in PostgreSQL (`jobs`, `aiid_jobs` tables)
- **Worker service**: Background processor running the multi-agent extraction pipeline (`app/workers/worker_service.py`)
- **Discovery service**: RSS feed monitor that auto-enqueues new content (`app/workers/discovery_service.py`)
- **Agents**: Triage, router, critic, coverage-planner (`app/agents/`)
- **Validators**: AIID, MIT, ATLAS, NIST, OECD cross-source validation (`app/validators/`)
- **LLM providers**: Local HF Transformers, AWS Bedrock, AWS SageMaker, OpenAI, Cisco (`app/llm/`)
- **REST API**: ingest, jobs, articles, risks, analytics, review queue, admin, health, exports

### Frontend (React 18 + TypeScript + Vite)
- UI components: shadcn/ui on Radix UI primitives, Tailwind CSS
- Data: TanStack Query v5, Axios
- Routing: React Router v6
- Charts: Recharts
- Forms: React Hook Form + Zod
- Tests: Vitest + Testing Library

### Pipeline (summary)
1. Content ingested (URL/PDF/text/RSS) → job row created
2. Worker pulls job → `triage_agent` filters non-AI content
3. `router_agent` selects specialist → `extract_with_auto_chunking` runs LLM extraction
4. Stub-leak guard + evidence verification + `hallucination_guard`
5. Optional `critic_agent` re-pass → taxonomy normalize + tagging
6. Cross-source validators aggregate external catalogs → risks persisted
7. Low-confidence extractions routed to human review queue

See [`PIPELINE.md`](./PIPELINE.md) for the full pipeline spec.

---

## Quick Start with Docker Compose (Recommended)

The local compose file is self-contained — it starts PostgreSQL, the FastAPI web app, the worker, and the discovery service in one command.

### Prerequisites
- Docker and Docker Compose
- 16 GB+ RAM recommended when running local LLM inference (worker has a 12 GB limit, 6 GB reservation). If you use AWS Bedrock or SageMaker instead of local models, 4–8 GB is sufficient.

### Setup

```bash
git clone <repo>
cd ai-risk-crawler-mvp-starter

# Copy and edit environment
cp .env.example .env
# Edit .env — the defaults work out of the box against the bundled Postgres

docker compose -f docker-compose-local.yaml up --build
```

Services started by `docker-compose-local.yaml`:

| Service   | Port        | Purpose                                                   |
| --------- | ----------- | --------------------------------------------------------- |
| db        | 5433 → 5432 | PostgreSQL 16 (bundled, persisted in `pgdata` volume)     |
| web       | 8000        | FastAPI app with `--reload` (hot code reload)             |
| worker    | —           | Preloads LLM, processes jobs; 12 GB memory limit          |
| discovery | —           | Polls RSS sources and auto-ingests new content            |

Volumes mounted into containers:
- `./` → `/app` (live code editing)
- `./models` → `/app/llm_models` (cached HF models, visible in workspace)
- `./logs` → `/app/logs` (log files, visible in workspace)
- `~/.aws` → `/root/.aws:ro` (worker only — AWS credentials for Bedrock/SageMaker)

### GPU support

```bash
docker compose -f docker-compose-local.yaml -f docker-compose-gpu.yaml up --build
```

The GPU override sets `FORCE_CPU=false` and requests an NVIDIA device for the worker.

### Production compose

`docker-compose.yml` is a thinner variant meant for an externally managed database (no `db` service; reads `DATABASE_URL` and `DB_*` vars from the environment). It includes `web`, `worker`, and `discovery` with named `models_cache` and `app_logs` volumes and a healthcheck on `/health`.

### Useful commands

```bash
docker compose -f docker-compose-local.yaml up -d          # detached
docker compose -f docker-compose-local.yaml logs -f worker # tail worker
docker compose -f docker-compose-local.yaml down           # stop
docker stats                                               # live memory
```

---

## Configuration

### Environment variables (`.env`)

See `.env.example` for the authoritative, commented list. Summary:

**Database**
- `DATABASE_URL` — PostgreSQL URL. For the bundled `docker-compose-local.yaml`, the default `postgresql://airisk:airisk_dev@db:5432/airisk_db` works as-is.

**CORS**
- `CORS_ORIGINS` — comma-separated allowed origins (default `http://localhost:5173,http://localhost:8000`).

**LLM — local (Hugging Face Transformers)**
- `LOCAL_MODEL_ID` — default `Qwen/Qwen2.5-1.5B-Instruct` (~3 GB RAM). Other options: `Qwen/Qwen2.5-3B-Instruct` (~6 GB), `fdtn-ai/Foundation-Sec-8B-Instruct` (~16 GB).
- `MODEL_CACHE_DIR` — set to `/app/llm_models` inside the container.
- `FORCE_CPU` — `true` in the local compose (override to `false` via `docker-compose-gpu.yaml`).
- `HF_TOKEN` — required for gated models (e.g. Foundation-Sec-8B).

**LLM — AWS Bedrock (recommended for production; serverless)**
- `USE_BEDROCK` — `true` to enable (default `false`).
- `BEDROCK_MODEL` — e.g. `claude-3-5-haiku` (recommended), `claude-3-5-sonnet`, `claude-3-haiku`.
- `AWS_REGION` — default `us-east-1`.
- AWS credentials are resolved from env vars, `~/.aws/credentials`, or the instance IAM role.

**LLM — AWS SageMaker**
- `USE_SAGEMAKER` — `true` to enable.
- `SAGEMAKER_MODEL_ID` — e.g. `fdtn-ai/Foundation-Sec-8B`.
- `SAGEMAKER_ENDPOINT_NAME` — deployed endpoint name.
- `SAGEMAKER_ROLE_ARN` — IAM role for deployment.
- `SAGEMAKER_INSTANCE_TYPE` — e.g. `ml.g5.2xlarge` (default).

**Discovery / auto-ingest**
- `AUTO_INGEST_INTERVAL_MIN` — default `30`.
- `AUTO_INGEST_MAX_PER_CYCLE` — default `5` in the Dockerfile, `10` in `docker-compose.yml`.

**Logging**
- `LOG_LEVEL` — default `INFO`.

### Source configuration

RSS feeds and URLs monitored by the discovery service live in `config/sources.yaml`. There is also a mirrored `app/config/sources.yaml` plus `app/config/sandbox_urls.txt` (allowlist) and `app/config/taxonomy_keywords.json`.

---

## API

The app is served by FastAPI at `http://localhost:8000`. Interactive docs at `/docs`, OpenAPI JSON at `/openapi.json`. `GET /` redirects to `/docs`.

### Ingestion & extraction

```bash
# Ingest a URL (query param)
curl -X POST "http://localhost:8000/ingest/url?url=https://example.com"

# Ingest a PDF (query param)
curl -X POST "http://localhost:8000/ingest/pdf?url=https://example.com/doc.pdf"

# Ingest raw text (JSON body)
curl -X POST "http://localhost:8000/ingest/raw" \
  -H "Content-Type: application/json" \
  -d '{"text": "your text here"}'

# Run extraction synchronously on a block of text
curl -X POST "http://localhost:8000/extract" \
  -H "Content-Type: application/json" \
  -d '{"text": "your text here"}'

# Chunked extraction
curl -X POST "http://localhost:8000/extract_chunked" \
  -H "Content-Type: application/json" \
  -d '{"text": "your text here"}'
```

### Data access

- `GET /articles`, `GET /articles/{id}` — ingested articles
- `GET /risks`, `GET /risks/{id}` — extracted risks
- `GET /api/jobs`, `GET /api/jobs/stats`, `GET /api/jobs/{id}`, `POST /api/jobs`, `DELETE /api/jobs/{id}`, `PATCH /api/jobs/{id}/status`, `POST /api/jobs/{id}/retry`, `POST /api/jobs/bulk-delete` — job queue (note the `/api` prefix).
- `GET /api/aiid-jobs/...` — AIID-specific jobs (same shape).
- `GET /api/analytics/summary`, `/articles`, `/risks`, `/risks/recent`, `/categories`, `/tags`, `/analysis/scores`, `/analysis/quality` — analytics for the dashboard.
- `GET /dashboard/summary`, `/dashboard/risk-domains`, `/dashboard/risk-categories`, `/dashboard/industries`, `/dashboard/platform-metrics` — dashboard JSON (additional HTML views exist under `/dashboard/*`).

### Review queue

- `GET /pending`, `GET /pending/count`
- `POST /{risk_id}/verdict`
- `GET /samples`, `POST /samples/{id}/promote`, `POST /samples/{id}/retire`
- `GET /prompt-versions`, `POST /prompt-versions`, `POST /prompt-versions/{id}/activate`

### Admin

- `POST /admin/worker/start`, `POST /admin/worker/stop`, `GET /admin/worker/status`
- `POST /admin/discovery/start`, `POST /admin/discovery/stop`, `GET /admin/discovery/status`
- `POST /admin/reset-stuck-jobs`, `POST /admin/cleanup`
- `POST /switch_llm`, `GET /llm_status`
- `POST /import/aiid`
- `GET /export/risks.xlsx`
- `POST /db/reset` (destructive)

### Health

- `GET /health`, `GET /health/ready`, `GET /health/live`, `GET /health/schema`, `GET /health/detailed`

---

## Frontend

The React client lives in `app/client/`.

### Development

```bash
cd app/client
npm install
npm run dev       # Vite dev server on http://localhost:5173
npm run build     # production build
npm run preview   # serve the production build
npm run lint
npm test          # vitest run
npm run test:watch
```

The dev server proxies `/import` and `/export` to `http://localhost:8000` (see `app/client/vite.config.ts`).

### Structure

```
app/client/
├── src/
│   ├── components/      # NavLink + ui/, dashboard/, layout/ subfolders
│   ├── pages/           # Admin, Articles, Dashboard, Jobs, NotFound, Review, Risks, Settings
│   ├── hooks/           # custom React hooks
│   ├── lib/             # API client + utilities
│   ├── test/            # Vitest tests
│   ├── App.tsx
│   └── main.tsx
├── public/
└── package.json
```

### Stack versions
React 18.3 · Vite 8 · TypeScript 5.8 · Tailwind 3.4 · TanStack Query 5.83 · React Router 6.30 · Recharts 2.15 · React Hook Form 7.61 · Zod 3.25 · Axios 1.13 · Vitest 3.2.

---

## Database

`docker-compose-local.yaml` provisions PostgreSQL 16 automatically. If you prefer an external database, remove the `db` service (or use `docker-compose.yml`) and set `DATABASE_URL` accordingly.

### ORM models (`app/models/`)

| Model           | Table              | Purpose                                         |
| --------------- | ------------------ | ----------------------------------------------- |
| `Article`       | `articles`         | ingested source documents                       |
| `Job`           | `jobs`             | generic processing jobs                         |
| `AIIDJob`       | `aiid_jobs`        | AIID import jobs                                |
| `Risk`          | `risks`            | extracted risks (schema-validated)              |
| `Extraction`    | `extractions`      | per-extraction metadata + quality scores        |
| `RiskReview`    | `risk_reviews`     | human review verdicts                           |
| `FeedbackSample`| `feedback_samples` | samples that can be promoted to a gold set      |
| `PromptVersion` | `prompt_versions`  | versioned prompts                               |
| `Tag`           | `tags`             | tag dictionary                                  |
| `Control`       | `controls`         | security-control catalog entries                |

Startup migrations run from `app/startup.py`; there is also a bare-bones `schema.sql` kept for reference (`documents`, `chunks`, `extracted_risks`, `controls`, `risk_control_links`, `runs`), though the live schema is driven by SQLAlchemy models.

Destructive reset (development only):

```bash
python app/reset_db.py
# or
curl -X POST -F "confirm=yes" http://localhost:8000/db/reset
```

---

## Risk schema

Every extraction is validated against [`app/risk_schema.json`](./app/risk_schema.json) (`AIRiskExtractionV5`). Top-level shape:

- `risk` — `risk_title`, `domains` (7-domain taxonomy enum), `description`, `attack_vector`, `observable_indicators`, `data_to_identify_risk`, `evidence_sources`, `intent` (Malicious/Accidental/Systemic/Unknown), `timing`, `risk_type_detected`, `primary_risk` (Technical/Operational/Business), `secondary_risks` (11 enum values), `sector` (Public/Private/Non-Profit), `industry`.
- `controls[]` — `control_ref`, `name`, `why`, `score` (0–1).
- `analysis` — `risk_identified`, `article_context`, `alignment_reasoning`.
- `justification` — `decision_rationale`, `taxonomy_mapping`, `evidence_breakdown[]`, `self_assessment` (component scores summing to a 0–100 total with a confidence level).

The 7-domain taxonomy is enumerated in [`RISK_TAXONOMY.md`](./RISK_TAXONOMY.md).

---

## Development without Docker

```bash
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# Start PostgreSQL locally and point DATABASE_URL at it, then:
uvicorn app.main:app --reload --port 8000

# In separate terminals:
python app/workers/worker_service.py
python app/workers/discovery_service.py
```

`app/startup.py` runs schema migrations on boot — the first request will create tables if they do not exist.

---

## Tests

Python tests are under `tests/`:

```bash
pytest tests/
```

Covered components: `triage_agent`, `router_agent`, `critic_agent`, `coverage_planner`, `hallucination_guard`, `llm_tools`, `owasp_catalog`, `prompt_loader`, `schema`, `taxonomy_normalizer`, validators (`aiid`, `validators_local`).

Frontend tests:

```bash
cd app/client && npm test
```

---

## Utilities

- `python export_extractions.py [model_name] [output_file.csv]` — exports `extractions ⋈ risks` to CSV, optionally filtered by `model_name`. Reads `DATABASE_URL` from `.env` and rewrites `host.docker.internal` to `localhost` for host-side execution.
- `python app/preload_model.py` — pre-downloads the LLM so the worker starts faster; runs automatically as part of the worker command.
- `python app/reset_db.py` — drops and recreates the schema.

---

## Project structure

```
.
├── app/
│   ├── main.py                  # FastAPI entrypoint
│   ├── startup.py               # migrations + app bootstrap
│   ├── db.py                    # SQLAlchemy session
│   ├── job_factory.py           # job creation helpers
│   ├── preload_model.py         # LLM preloader
│   ├── reset_db.py              # destructive schema reset
│   ├── risk_quality.py          # quality metrics
│   ├── risk_schema.json         # extraction JSON schema
│   ├── schemas_helper.py
│   ├── topic_filter.py
│   ├── aid_import.py            # AIID import script
│   ├── ingest_service.py
│   ├── admin_tools/             # admin_tools.py, cleanup_stubs.py
│   ├── agents/                  # coverage_planner, critic, router, triage
│   ├── catalogs/                # OWASP + other control catalogs
│   ├── client/                  # React + Vite frontend
│   ├── config/                  # sources.yaml, taxonomy_keywords.json, sandbox_urls.txt
│   ├── exports/                 # export_routes.py + helpers
│   ├── ingestion/               # pipeline, fetchers, filters
│   ├── llm/                     # bedrock, sagemaker, local, openai, cisco, repair, tools/, prompts/
│   ├── models/                  # SQLAlchemy ORM models
│   ├── prompts/                 # prompt templates
│   ├── quality/                 # hallucination_guard
│   ├── risk_processing/         # merge + post-processing
│   ├── routes/                  # FastAPI routers
│   ├── static/                  # static assets served at /static
│   ├── templates/               # Jinja templates for /dashboard HTML views
│   ├── utils/                   # fetch/extract utilities
│   ├── validators/              # aiid, mit, atlas, nist, oecd + aggregator
│   └── workers/                 # worker_service, discovery_service, rss_discovery, state
├── config/sources.yaml          # discovery sources (root-level)
├── data/                        # runtime data
├── exports/                     # generated export files
├── infra/                       # AWS/Docker infrastructure
├── tests/                       # pytest suite
├── Dockerfile
├── docker-compose-local.yaml    # development (bundled Postgres)
├── docker-compose.yml           # production (external DB)
├── docker-compose-gpu.yaml      # NVIDIA GPU override for local
├── requirements.txt
├── schema.sql                   # reference schema (live schema is ORM-driven)
├── export_extractions.py        # CSV export utility
├── PIPELINE.md                  # detailed pipeline spec
├── aws-deployment.md            # AWS deployment guide
└── RISK_TAXONOMY.md             # 7-domain risk taxonomy
```

---

## Troubleshooting

**Worker OOM (out of memory)**
- Switch to a smaller `LOCAL_MODEL_ID` (e.g. `Qwen/Qwen2.5-1.5B-Instruct`), or
- Switch to Bedrock (`USE_BEDROCK=true`, `BEDROCK_MODEL=claude-3-5-haiku`), which moves inference off the container.
- Raise the `memory: 12G` limit in `docker-compose-local.yaml` if you have more RAM.

**Database connection failed**
- Verify the `db` service is healthy: `docker compose -f docker-compose-local.yaml ps`
- If running the web app on the host while DB is in Docker, use `localhost:5433` instead of `db:5432`.

**Worker not processing jobs**
- Hit `GET /admin/worker/status` and `POST /admin/worker/start` if it is off. Worker/discovery default to OFF on startup (see `app/main.py`).
- Check `docker compose -f docker-compose-local.yaml logs -f worker` for preload or LLM errors.

**Frontend cannot reach the API**
- Confirm `CORS_ORIGINS` includes the Vite dev origin (`http://localhost:5173`).
- The Vite proxy only rewrites `/import` and `/export`; all other API calls use the full `http://localhost:8000` URL via the Axios client in `app/client/src/lib/`.

---

## Further reading

- [`PIPELINE.md`](./PIPELINE.md) — end-to-end pipeline, agent responsibilities, prompt flow, error handling.
- [`aws-deployment.md`](./aws-deployment.md) — deployment guide for ECS Fargate, RDS, Bedrock, and SageMaker.
- [`RISK_TAXONOMY.md`](./RISK_TAXONOMY.md) — the 7-domain taxonomy used by the schema.

---

## Tech stack

**Backend**: FastAPI · SQLAlchemy · PostgreSQL 16 · Hugging Face Transformers · AWS Bedrock / SageMaker / OpenAI clients · Trafilatura · pdfminer · feedparser · jsonschema

**Frontend**: React 18 · TypeScript · Vite · Tailwind CSS · shadcn/ui (Radix UI) · TanStack Query · React Router · Recharts · React Hook Form + Zod · Vitest

**Infrastructure**: Docker + Docker Compose · multi-stage CPU-only build · optional NVIDIA GPU override · named volumes for model cache and logs
