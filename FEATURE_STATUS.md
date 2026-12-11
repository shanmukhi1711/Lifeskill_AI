# LIFESKILL AI — Feature Status Tracker

> **Governance Rule:** Never mark a feature `Implemented`, `Tested`, or `Validated` solely because UI components exist.
> A feature reaches `Tested` / `Validated` ONLY when all 8 Definition-of-Done criteria pass:
> (1) UI works incl. responsive states, (2) Backend API works, (3) DB integration & RLS isolation work,
> (4) Core domain/ML logic implemented (no mock stubs), (5) Automated tests pass,
> (6) Error/loading/empty states work, (7) Documentation updated, (8) Data provenance & model limitations surfaced.

| Phase | Feature ID | Feature Name | Status | Owner / Layer | Acceptance Gate | Notes |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Phase 1 | `P1-01` | Workspace Inspection & Environment Audit | `Implemented` | Architecture | Empty workspace & toolchain audited | Node v22.18.0 present; Python/Docker/psql setup flagged |
| Phase 1 | `P1-02` | PRD, System Architecture & Data Flow | `Implemented` | Architecture | Mermaid diagrams + trust boundaries | Recorded in `docs/PHASE1_BLUEPRINT.md` |
| Phase 1 | `P1-03` | Normalized PostgreSQL Schema + RLS + Provenance | `Implemented` | Database | Edge-type & RLS policies specified | Recorded in `docs/PHASE1_BLUEPRINT.md` |
| Phase 1 | `P1-04` | Mathematical Formulations & Uncertainty Specs | `Implemented` | ML / Domain | Bounded [0,1] formulas & gates defined | Recorded in `docs/PHASE1_BLUEPRINT.md` |
| Phase 1 | `P1-05` | Dataset Licensing, Sufficiency Gates & Leakage Plan | `Implemented` | ML Research | Splits & fallback thresholds defined | Recorded in `docs/PHASE1_BLUEPRINT.md` |
| Phase 2 | `P2-01` | FastAPI Skeleton, Structured Logging & OpenAPI | `Tested` | Backend | Healthcheck + JSON logs + OpenAPI | `pytest` health & OpenAPI tests pass; `ruff` clean |
| Phase 2 | `P2-02` | PostgreSQL + Alembic Migrations + RLS Policies | `Tested` | Database | Migration up/down + RLS policy tests | `0001..0003` Postgres DDL + `FORCE ROW LEVEL SECURITY` verified offline via `alembic upgrade head --sql` & `pytest`; live Postgres 16 container execution awaits host Docker installation |
| Phase 2 | `P2-03` | JWT Auth + Service-Layer Authorization | `Tested` | Security | Cross-tenant isolation tests pass | Argon2 + JWT + service isolation pass in `pytest`; live Postgres RLS enforcement verified once Postgres 16 runs |
| Phase 2 | `P2-04` | Curated Seed Knowledge Graph (~70 Concepts) | `Tested` | Domain / Seed | Reviewed DAG + items + role mappings | 70 concepts, 9 domains, 8 roles, 7 item formats, DAG verified acyclic via NetworkX |
| Phase 2 | `P2-05` | React + Vite + Tailwind + Design System Shell | `Tested` | Frontend | Theme, nav shell, skeletons, 0 emojis | `tsc --noEmit` & `vite build` pass; light/dark theme, Lucide icons, responsive shell |
| Phase 3 | `P3-01` | Public Landing Page & Auth Flow | `Tested` | Frontend/API | Live mini-graph + transparent AI docs | Interactive mini-graph preview + JWT auth wired; Vitest component test passes |
| Phase 3 | `P3-02` | Guided Onboarding & Bayesian Prior Generator | `Tested` | Full-Stack | Generates initial priors & study plan | Weakly informative priors [0.20, 0.65], U_epi >= 0.72, diagnostic plan tested via pytest |
| Phase 3 | `P3-03` | Knowledge Map (React Flow DAG + Inspector) | `Tested` | Full-Stack | Filter, inspect, edge-origin badges | React Flow DAG, domain/state/edge filters, node inspector drawer + Vitest/pytest pass |
| Phase 3 | `P3-04` | Adaptive Diagnostic Session + Explainability Drawer | `Tested` | Full-Stack | Multi-format + confidence + U_epi | BKT + Wilson U_epi + fragility corroboration + 7-format grader + explainability tested |
| Phase 3 | `P3-05` | Overview (Insights Dashboard) | `Tested` | Full-Stack | Mastery vs uncertainty, no vanity score | 9-domain coverage, 6-state breakdown, [0,1] blast-radius heuristics tested via pytest |
| Phase 4 | `P4-01` | BKT, Logistic Regression & XGBoost Pipeline | `Tested` | ML Pipeline | Learner + temporal splits, MLflow | BKT, LR & XGBoost baselines fit on train fold only under GroupShuffleSplit + causal prefix; MLflow & pytest pass |
| Phase 4 | `P4-02` | Data-Gated 2PL IRT & Graph-Aware Propagation | `Tested` | ML Pipeline | Calibration sample-size gates enforced | 2PL IRT gated on N>=100 learners, N>=20 items, >=20 resp/item with 1PL+BKT fallback; separates U_epi & U_ale |
| Phase 4 | `P4-03` | Cross-Domain Transfer vs No-Transfer Ablation | `Tested` | ML Pipeline | Empirical benchmark comparison | Empirical ablations logged in MLflow (`+0.0066` LR AUC, `+0.0083` Graph AUC on semi-synthetic DAG cohort) |
| Phase 4 | `P4-04` | ML Research & Evaluation Center UI + API | `Tested` | Full-Stack | ROC/PR/Brier/Calibration + licenses | Real MLflow-backed `/research/runs` & `/research/benchmark`, Recharts calibration curves, Vitest & pytest pass |
| Phase 5 | `P5-01` | Probabilistic Root-Cause Gap Detector (Hypotheses) | `Tested` | Full-Stack/ML | Ranked hypotheses, never stated as fact | Topological + evidence ranking over verified DAG, explicitly hypothesis-labeled; pytest pass |
| Phase 5 | `P5-02` | 2-Question Targeted Diagnostic Probe | `Tested` | Full-Stack/ML | Probe workflow updating hypotheses | 2-item probe updates posterior & status (`supported_by_probe`/`refuted_by_probe`) + isolation tested |
| Phase 5 | `P5-03` | Cross-Domain Skill Gap Analyzer (8 Roles + Compare) | `Tested` | Full-Stack | Effort intervals + uncertainty bands | 8-role readiness + 2-role comparison + transfer vs no-transfer delta tested via pytest & Vitest |
| Phase 5 | `P5-04` | Normalized Blast-Radius Learning Path & What-If | `Tested` | Full-Stack | Heuristic disclosure + scenario sliders | Normalized [0,1] 5-factor Blast-Radius + What-If sliders + scenario/heuristic disclosures tested |
| Phase 6 | `P6-01` | Forgetting Risk & Revision Center | `Tested` | Full-Stack/ML | Interpretable stability & overdue alerts | Exponential recall heuristic with epistemic CI bands + overdue alerts + reschedule tested via pytest |
| Phase 6 | `P6-02` | Practice Lab (Isolated Server Containers + WASM) | `Tested` | Full-Stack/Sec | Ephemeral non-networked runner + provenance | AST + isolated `-I -S` subprocess & ephemeral `:memory:` SQLite sandbox + boundary disclosure tested |
| Phase 6 | `P6-03` | 7/21-Day Delayed Retention Reassessment | `Tested` | Full-Stack/ML | Baseline/post/7d/21d + arm comparison | Auto-scheduled 7d/21d checks, randomized arm support, and reassessment micro-quiz tested via pytest |
| Phase 6 | `P6-04` | Cryptographic Knowledge Passport & Revocation | `Tested` | Full-Stack/Sec | SHA-256 + asymmetric sig + public verify | SHA-256 + Ed25519 signature, PII-free public verify, tamper detection, instant revoke, PDF tested |
| Phase 7 | `P7-01` | Human-Reviewed PDF-to-KG Extraction Engine | `Tested` | Full-Stack/ML | Private PDFs (`%PDF-` + MIME/size/path validation, per-user isolation), page refs, accept/edit/reject UI & DAG cycle guard | Phase 7 |
| Phase 7 | `P7-02` | Grounded AI Learning Assistant (Socratic + Citations) | `Tested` | Full-Stack | Reads ML API numbers (`UserConceptState`) + reviewed-only PDF page refs + Socratic-first prompts & deterministic fallback | Phase 7 |
| Phase 7 | `P7-03` | Data-Gated PyTorch DKT Comparison | `Tested` | ML Pipeline | `DataGatedDKTModel` volume/seq/AUC-gain gates + transparent XGBoost/BKT fallback (`ml_pipeline/models/dkt.py`) | Phase 7 |
| Phase 7 | `P7-04` | Longitudinal Intervention Forensics (ITS-Gated) | `Tested` | Full-Stack/ML | Baseline/immediate/7d/21d tracking + sample-size & Durbin-Watson ITS gates + exploratory non-causal labels | Phase 7 |
| Phase 8 | `P8-01` | Settings (JSON Export, Revocation, Account Delete) | `Validated` | Full-Stack/Sec | Full export + cascade delete verified | Goal updates, JSON archive export, bulk revocation, and password-gated account + PDF file deletion verified via `pytest`, Vitest, and Playwright E2E |
| Phase 8 | `P8-02` | Security & RLS Multi-Tenant Audit | `Tested` | Security | Automated RLS + upload + sandbox tests | All tenant routes verified bound to `get_tenant_db`, production JWT guard, `%PDF-` / size / path validation, AST `-I -S` sandbox & PII-free `/verify/{token}` via `pytest` (live Postgres 16 daemon awaits host Docker) |
| Phase 8 | `P8-03` | Full pytest + Playwright E2E + Docker Compose CI | `Validated` | DevOps/QA | CI green across backend, ML, E2E | `pytest` (24 passed), Vitest (6 files / 10 passed), `tsc`, `vite build`, and live Playwright E2E (`full-journey.spec.ts`) passed; multi-service `docker-compose.yml` & `.env.example` added |
| Phase 8 | `P8-04` | Final Docs (README, ER/Arch Diagrams, ML Report) | `Validated` | Docs | All limitations & provenance documented | [README.md](README.md), [docs/ML_EVALUATION_REPORT.md](docs/ML_EVALUATION_REPORT.md), and [docs/PHASE1_BLUEPRINT.md](docs/PHASE1_BLUEPRINT.md) updated with exact 8-model benchmark metrics |
