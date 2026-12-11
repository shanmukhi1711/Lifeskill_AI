# LIFESKILL AI

> *"Understand What You Know. Discover What You're Missing. Master What Comes Next."*

**LIFESKILL AI** is an evidence-driven, uncertainty-aware **Cross-Domain Personal Knowledge Intelligence System** across 9 connected computing, mathematics, probability/statistics, systems, and machine learning domains (~70 curated concepts, 8 career role benchmarks).

---

## Core Scientific & Epistemic Principles

1. **Separated Epistemic Signals:** Never collapses competence into one vanity score. Separately tracks **Mastery Probability $P(L)$**, **Epistemic Uncertainty** (95% Wilson CI width / evidence sparsity), **Aleatoric Uncertainty**, and **Fragile Mastery Risk** (normalized latency $\times$ confidence mismatch $\times$ distractor misconception with multi-item corroboration).
2. **Causal Rigor on Prerequisites:** Distinguishes `expert_prerequisite`, `transfer_link`, `statistical_dependency`, `pdf_candidate`, and `validated_causal` edges. Root-cause diagnoses are strictly labeled **hypotheses**, and the **2-Question Probe** acts as targeted diagnostic evidence rather than proof.
3. **Human-Reviewed PDF-to-KG Extraction:** Uploaded PDFs undergo MIME, `%PDF-` magic-byte, size (`<= 25 MB`), and path sanitization checks, remain private per user, preserve page-level citations, and require explicit **accept / edit / reject** approval before entering the active graph or Grounded Assistant citations.
4. **Transparent Decision-Support Priority:** Blast-Radius learning paths normalize factors to `[0, 1]` and label What-If timelines explicitly as scenario estimates.
5. **Cryptographic Knowledge Passports:** Combines deterministic **SHA-256** payload digests with server-side **Ed25519** digital signatures, read-only PII-free `/verify/:token` endpoints, PDF dossier export, and instant revocation.
6. **Defense-in-Depth Isolation:** FastAPI service dependencies bind PostgreSQL Row-Level Security (`SET LOCAL app.current_user_id` via `get_tenant_db` and `FORCE ROW LEVEL SECURITY`), while server-side code challenges execute inside restricted subprocess limits (and client-side WASM modes are labeled strictly client-side).

---

## Architecture & Data Flow

```mermaid
flowchart LR
    UI["React 18 + TypeScript + Tailwind + React Flow (13 Views)"] -->|"Bearer JWT + REST JSON"| API["FastAPI v1 Routers (/api/v1/*)"]
    API -->|"Depends(get_tenant_db)"| RLS["PostgreSQL 16 (FORCE ROW LEVEL SECURITY) / SQLite Dev"]
    API -->|"Deterministic State & Graph Logic"| Core["Services: BKT/Wilson, Fragility, Root-Cause, Blast-Radius, ITS"]
    API -->|"Isolated Subprocess / Memory SQLite"| Lab["Practice Lab Sandbox"]
    API -->|"Ed25519 + SHA-256"| KP["Knowledge Passport & /verify/:token"]
    ML["ml_pipeline/ (BKT, LogReg, XGBoost, Data-Gated 2PL IRT & PyTorch DKT)"] -->|"Zero-Leakage Runs + MLflow"| API
```

---

## Database ER Overview (Normalized Tables)

```mermaid
erDiagram
    users ||--o{ user_goals : owns
    users ||--o{ diagnostic_sessions : runs
    users ||--o{ evidence_events : records
    users ||--o{ user_concept_states : maintains
    users ||--o{ root_cause_hypotheses : inspects
    users ||--o{ learning_interventions : logs
    users ||--o{ retention_schedules : tracks
    users ||--o{ code_submissions : submits
    users ||--o{ uploaded_documents : uploads
    users ||--o{ knowledge_passports : issues
    domains ||--o{ concepts : groups
    concepts ||--o{ concept_edges : connects
    concepts ||--o{ assessment_items : tests
    target_roles ||--o{ role_concept_requirements : requires
    uploaded_documents ||--o{ document_page_chunks : extracts
    knowledge_passports ||--o{ passport_share_tokens : exposes
```

PostgreSQL migrations (`0001_initial_schema_rls`, `0002_eval_run_details`, `0003_document_chunks`) apply `ENABLE` + `FORCE ROW LEVEL SECURITY` across all tenant-scoped tables under non-superuser role `lifeskill_app` (`NOBYPASSRLS`).

---

## Local & Docker Setup

### Option A: Docker Compose (Recommended for Full PostgreSQL 16 + RLS + MLflow)

1. Copy `.env.example` to `.env` and update `JWT_SECRET_KEY` (32+ chars).
2. Start PostgreSQL 16, MLflow, FastAPI backend, and React/Nginx frontend:
   ```bash
   docker compose up --build
   ```
3. Access:
   - Frontend: `http://localhost:3000`
   - Backend OpenAPI Docs: `http://localhost:8000/api/v1/docs`
   - MLflow UI: `http://localhost:5000`

### Option B: Local Windows / Linux Development (FastAPI + SQLite Dev + Vite)

**Backend:**
```powershell
cd backend
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```
*(Linux/macOS: use `python3 -m venv .venv && source .venv/bin/activate && pip install -e ".[dev]"`.)*

**Frontend:**
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

**Re-run 8-Model ML Benchmark:**
```powershell
set PYTHONPATH=backend;.
backend\.venv\Scripts\python.exe -m ml_pipeline.run_benchmark
```

---

## API Reference Summary (`/api/v1`)

| Prefix | Purpose |
|---|---|
| `/health` | Readiness & DB/RLS enforcement mode |
| `/auth` | Registration, login, JWT `/me`, `/goals` |
| `/graph` | Curated + reviewed private DAG, role benchmarks, concept inspection |
| `/onboarding` | Target role/budget intake & Bayesian prior initialization |
| `/diagnose` | Adaptive diagnostic sessions, uncertainty reduction, explainability |
| `/overview` | Epistemic health breakdown, top blast-radius gaps, forgetting alerts |
| `/root-cause` | Hypothesis-labeled root-cause ranking & 2-Question Diagnostic Probe |
| `/gaps` | 8-role Career Skill Gap Analyzer & 2-role side-by-side comparison |
| `/path` | Normalized `[0, 1]` Blast-Radius learning path & What-If simulator |
| `/lab` | Isolated code/SQL/ML-eval Practice Lab & rubric grading |
| `/revision` | Decay risk, 7/21-day scheduled retention checks, A/B comparison arms |
| `/passports` | SHA-256 + Ed25519 signing, PDF export, revocation, PII-free `/verify/{token}` |
| `/pdfs` | Private PDF upload validation, page extraction, accept/edit/reject review queue |
| `/assistant` | Grounded Socratic AI Learning Assistant (ML numbers + reviewed PDF citations) |
| `/research` | ML benchmark runs, calibration curves, transfer ablations, assumption-gated ITS forensics |
| `/settings` | Goal updates, JSON data export, bulk passport revocation, account & file deletion |

---

## Documentation & Governance

- Engineering Blueprint & Mathematical Spec: [docs/PHASE1_BLUEPRINT.md](docs/PHASE1_BLUEPRINT.md)
- ML Benchmark & Model Comparison Report: [docs/ML_EVALUATION_REPORT.md](docs/ML_EVALUATION_REPORT.md)
- Live Feature Status Tracker: [FEATURE_STATUS.md](FEATURE_STATUS.md)

## Known Limitations
- **Live PostgreSQL 16 Daemon Check:** On hosts without Docker installed, local development defaults to async SQLite while PostgreSQL RLS SQL generation is verified via offline Alembic DDL (`alembic upgrade head --sql`) and automated migration audits (`tests/test_auth_rls.py`, `tests/test_phase8_settings_security.py`); CI (`.github/workflows/ci.yml`) runs against live PostgreSQL 16.
- **External Academic Datasets:** `ASSISTments`, `Riiid!/EdNet`, and `PSLC DataShop` are restricted to non-commercial academic research licenses and not bundled in this repository; schema adapters are unit-tested and ready for local dataset files.
- **Practice Lab Container Isolation:** Local subprocess isolation enforces AST filtering, restricted environment (`-I -S`), and execution timeouts; production multi-tenant deployments should wrap worker evaluation in dedicated rootless gVisor/Firecracker/Docker `--network=none` containers.
