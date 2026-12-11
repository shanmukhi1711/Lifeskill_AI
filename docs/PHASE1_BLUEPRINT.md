# LIFESKILL AI — Phase 1 Engineering Blueprint & PRD

> **"Understand What You Know. Discover What You're Missing. Master What Comes Next."**
> Document Version: `1.0.0` (Phase 1) | Last Updated: `2026-12-10`

---

## 1. Product Requirements Document (PRD) Summary

### 1.1 Vision & Epistemic Core
LIFESKILL AI is an evidence-driven, uncertainty-aware **Cross-Domain Personal Knowledge Intelligence System**. Unlike generic LMS platforms or quiz apps, it models each learner's state continuously across connected technical domains while rigorously separating:
1. **Mastery Probability $P(L)$** — probability of concept competence given sequential evidence.
2. **Epistemic Uncertainty $U_{\text{epi}}$** — ignorance driven by sparse, stale, or low-discrimination evidence (never claiming mastery from 1 correct item or self-report).
3. **Aleatoric Uncertainty $U_{\text{ale}}$** — irreducible item stochasticity (slip/guess noise), surfaced wherever the active model supports decomposition.
4. **Fragile Mastery Risk $R_{\text{fragile}}$** — calibrated risk that apparent competence masks overconfidence, misconception distractors, latency anomalies, or rapid forgetting.

### 1.2 Target Users & Core Journeys
- **Students & Self-Directed Learners:** Map conceptual gaps across CS, math, data, and engineering; trace root-cause prerequisites probabilistically; study with spaced retention checks.
- **Career Switchers & Working Engineers:** Benchmark current validated skills against 8 target roles (*ML Engineer, AI Engineer, Data Scientist, Data Analyst, Backend, Full-Stack, Software Engineer, MLOps*), simulate study-budget trade-offs, and share cryptographically verifiable Knowledge Passports.

### 1.3 Non-Negotiable Scientific & Security Guardrails
1. NetworkX prerequisite graphs are **not** presented as causal Bayesian networks; schema & UI strictly distinguish `expert_prerequisite`, `statistical_dependency`, `transfer_link`, `pdf_candidate`, and `validated_causal` (the latter requiring documented causal assumptions).
2. Root-cause diagnoses are always labeled **hypotheses**; the 2-question challenge is a **targeted diagnostic probe**.
3. Fragile mastery requires latency normalization by format/difficulty and **corroborating evidence** (`>= 2` signals) before downgrading mastery.
4. PDF-extracted concepts/edges remain private, carry page-level provenance, and require human **accept/edit/reject** review before entering the learner's active graph.
5. Blast-Radius priority scoring is normalized to `[0, 1]` and explicitly disclosed as a **decision-support heuristic**.
6. Delayed retention is tracked at **7 days** and **21 days** post-intervention, with exploratory vs. comparison-condition labeling.
7. Knowledge Passports combine **SHA-256** payload digests with **asymmetric digital signatures** (Ed25519/ECDSA), read-only PII-free verification tokens, and instant revocation.
8. Multi-tenant isolation enforces **both** FastAPI service-layer authorization and **PostgreSQL Row-Level Security (RLS)**; server-side code execution uses isolated, network-disabled containers; client-side Pyodide/SQLite WASM is labeled strictly as client-side execution.

---

## 2. System Architecture & Data Flow

```mermaid
flowchart TD
    subgraph Client["Frontend (React 18 + TypeScript + Vite + Tailwind + React Flow)"]
        UI["13 App Pages (Knowledge Map, Diagnose, Gap Analyzer, Passport, ML Center)"]
        WASM["Optional Client WASM Runner (Pyodide / SQLite WASM - Client-Side Only)"]
    end

    subgraph API["FastAPI Backend (Python 3.11 + Pydantic v2 + SQLAlchemy 2.0 Async)"]
        Auth["JWT Auth + Service Authorization + DB Session Context (app.current_user_id)"]
        KG["Knowledge Graph Service (NetworkX DAG + Edge Provenance Filter)"]
        Diag["Adaptive Diagnostic & Mastery Service (BKT / LR / XGB / Gated 2PL IRT / Gated DKT)"]
        RC["Probabilistic Root-Cause Ranker & 2-Q Probe"]
        BR["Normalized Blast-Radius Heuristic & Role Gap Service"]
        Ret["Retention Scheduler (7d / 21d) & Intervention Forensics"]
        Pass["Passport Signer (SHA-256 + Ed25519) & Revocation Service"]
        PDF["Private PDF Extractor & Human Review Queue"]
        Tutor["Grounded AI Assistant (Reads ML API + Reviewed PDF Citations)"]
    end

    subgraph Isolation["Untrusted Execution & Storage Boundaries"]
        Sandbox["Ephemeral Code Runner Container (network=none, CPU/RAM/PID/Time Limits)"]
        ObjStore["Private Per-User PDF Storage (UUID paths, MIME/size validated)"]
    end

    subgraph Data["Persistence & ML Experimentation"]
        PG["PostgreSQL 15+ (Normalized Schema + Forced RLS Policies + Alembic)"]
        MLF["MLflow Tracking & ml_pipeline/ (Learner-Grouped + Temporal Splits)"]
    end

    UI -->|HTTPS JSON + Bearer JWT| Auth
    UI -->|Lightweight Browser Exercises| WASM
    Auth --> KG
    Auth --> Diag
    Auth --> RC
    Auth --> BR
    Auth --> Ret
    Auth --> Pass
    Auth --> PDF
    Auth --> Tutor
    Diag -->|Untrusted User Code| Sandbox
    PDF -->|Sanitized Upload| ObjStore
    KG --> PG
    Diag --> PG
    RC --> PG
    BR --> PG
    Ret --> PG
    Pass --> PG
    PDF --> PG
    MLF -->|Validated Models & Eval Metrics| Diag
    PG -->|Anonymized Export Under Splits| MLF
```

### Trust Boundaries
1. **Browser $\leftrightarrow$ FastAPI:** Untrusted network boundary; JWT validated on protected routes; public verification route accepts opaque token hash and returns zero PII.
2. **FastAPI $\leftrightarrow$ PostgreSQL:** Every authenticated DB session sets `SET LOCAL app.current_user_id = '<uuid>'`; `FORCE ROW LEVEL SECURITY` blocks cross-tenant reads/writes even on bug paths.
3. **FastAPI $\leftrightarrow$ Code Sandbox:** Untrusted user Python/SQL submissions run in ephemeral, non-networked, memory/CPU-capped containers (`seccomp`, read-only FS).
4. **FastAPI $\leftrightarrow$ PDF Storage:** Uploaded PDFs are checked by magic bytes (`%PDF-`), max byte size, SHA-256 hash, and stored under non-executable UUID keys scoped by `user_id`.

---

## 3. Normalized PostgreSQL Schema (with RLS & Provenance)

### 3.1 Core Identity & Goal Tables
- **`users`**: `id UUID PK`, `email CITEXT UNIQUE NOT NULL`, `password_hash TEXT NOT NULL`, `display_name TEXT NOT NULL`, `is_active BOOLEAN DEFAULT TRUE`, `created_at TIMESTAMPTZ`, `deleted_at TIMESTAMPTZ NULL`.
- **`user_goals`**: `id UUID PK`, `user_id UUID FK -> users(id) ON DELETE CASCADE`, `target_role_id UUID FK -> target_roles(id)`, `experience_level TEXT CHECK (experience_level IN ('beginner','intermediate','advanced','career_switcher'))`, `weekly_minutes_budget INT CHECK (weekly_minutes_budget BETWEEN 30 AND 4200)`, `target_deadline DATE NULL`, `updated_at TIMESTAMPTZ`.

### 3.2 Knowledge Graph & Provenance Tables
- **`domains`**: `id UUID PK`, `slug TEXT UNIQUE`, `name TEXT NOT NULL`, `display_order INT`.
- **`concepts`**:
  - `id UUID PK`, `user_id UUID NULL FK -> users(id) ON DELETE CASCADE` (`NULL` iff global curated seed concept)
  - `domain_id UUID FK -> domains(id)`, `slug TEXT NOT NULL`, `name TEXT NOT NULL`, `summary TEXT NOT NULL`
  - `difficulty_prior FLOAT CHECK (difficulty_prior BETWEEN -4.0 AND 4.0) DEFAULT 0.0`
  - `est_minutes_low INT CHECK (est_minutes_low > 0)`, `est_minutes_high INT CHECK (est_minutes_high >= est_minutes_low)`
  - `is_seed BOOLEAN NOT NULL DEFAULT FALSE`
  - `source_document_id UUID NULL FK -> uploaded_documents(id) ON DELETE CASCADE`
  - `source_page_start INT NULL`, `source_page_end INT NULL`, `extraction_confidence FLOAT NULL CHECK (extraction_confidence BETWEEN 0 AND 1)`
  - `review_status TEXT NOT NULL CHECK (review_status IN ('curated_verified','pending_review','accepted','edited','rejected'))`
  - Constraint: `CHECK ((is_seed = TRUE AND user_id IS NULL AND review_status = 'curated_verified') OR (is_seed = FALSE AND user_id IS NOT NULL))`
  - Unique Index: `uq_concepts_scope_slug ON concepts (COALESCE(user_id, '00000000-0000-0000-0000-000000000000'::uuid), slug)`
- **`concept_edges`**:
  - `id UUID PK`, `user_id UUID NULL FK -> users(id) ON DELETE CASCADE`
  - `source_concept_id UUID FK -> concepts(id) ON DELETE CASCADE`
  - `target_concept_id UUID FK -> concepts(id) ON DELETE CASCADE`
  - `edge_kind TEXT NOT NULL CHECK (edge_kind IN ('expert_prerequisite','statistical_dependency','transfer_link','pdf_candidate','validated_causal'))`
  - `causal_assumption_doc TEXT NULL`
  - `weight FLOAT NOT NULL DEFAULT 1.0 CHECK (weight BETWEEN 0.0 AND 1.0)`
  - `extraction_confidence FLOAT NULL CHECK (extraction_confidence BETWEEN 0.0 AND 1.0)`
  - `source_document_id UUID NULL FK -> uploaded_documents(id) ON DELETE CASCADE`
  - `source_page INT NULL`, `source_quote TEXT NULL`
  - `review_status TEXT NOT NULL CHECK (review_status IN ('curated_verified','pending_review','accepted','edited','rejected'))`
  - Constraints:
    - `CHECK (source_concept_id <> target_concept_id)`
    - `CHECK (edge_kind <> 'validated_causal' OR causal_assumption_doc IS NOT NULL)`
    - `CHECK (edge_kind = 'pdf_candidate' OR review_status <> 'pending_review')`
  - Indexes: `idx_edges_source (source_concept_id)`, `idx_edges_target (target_concept_id)`, `idx_edges_user_status (user_id, review_status)`.

### 3.3 Roles, Items & Evidence Tables
- **`target_roles`** (`id UUID PK`, `slug TEXT UNIQUE`, `name TEXT`, `description TEXT`) and **`role_concept_requirements`** (`role_id FK`, `concept_id FK`, `PK (role_id, concept_id)`, `required_mastery FLOAT CHECK (0..1)`, `importance_weight FLOAT CHECK (0..1)`).
- **`assessment_items`**:
  - `id UUID PK`, `concept_id UUID FK -> concepts(id)`, `item_format TEXT CHECK (item_format IN ('mcq','multi_select','code','sql','debugging','numerical','scenario'))`
  - `prompt_md TEXT`, `options_json JSONB`, `answer_key_json JSONB`, `misconception_distractors_json JSONB`
  - `difficulty_b FLOAT DEFAULT 0.0`, `discrimination_a FLOAT NULL`, `guess_c FLOAT DEFAULT 0.25`
  - `median_latency_ms INT CHECK (median_latency_ms > 0)`, `latency_iqr_log FLOAT DEFAULT 0.5`
  - `calibration_sample_n INT NOT NULL DEFAULT 0`, `irt_calibrated BOOLEAN NOT NULL DEFAULT FALSE`
  - `is_active BOOLEAN NOT NULL DEFAULT TRUE`
- **`diagnostic_sessions`**:
  - `id UUID PK`, `user_id UUID FK -> users(id) ON DELETE CASCADE`
  - `session_kind TEXT CHECK (session_kind IN ('onboarding','adaptive_diagnose','root_cause_probe','retention_7d','retention_21d','practice'))`
  - `target_concept_id UUID NULL FK -> concepts(id)`, `model_version TEXT NOT NULL`, `started_at TIMESTAMPTZ`, `completed_at TIMESTAMPTZ NULL`
- **`evidence_events`**:
  - `id UUID PK`, `user_id UUID FK -> users(id) ON DELETE CASCADE`, `session_id UUID FK -> diagnostic_sessions(id) ON DELETE CASCADE`
  - `item_id UUID FK -> assessment_items(id)`, `concept_id UUID FK -> concepts(id)`
  - `is_correct BOOLEAN NOT NULL`, `score FLOAT NOT NULL CHECK (score BETWEEN 0 AND 1)`
  - `response_latency_ms INT NOT NULL CHECK (response_latency_ms >= 0)`
  - `self_confidence FLOAT NOT NULL CHECK (self_confidence BETWEEN 0 AND 1)`
  - `selected_distractor_tag TEXT NULL`
  - `execution_provenance TEXT NOT NULL CHECK (execution_provenance IN ('server_sandbox','client_pyodide_wasm','client_sqlite_wasm','declarative_grader'))`
  - `question_selection_reason JSONB NOT NULL`, `created_at TIMESTAMPTZ NOT NULL DEFAULT now()`
  - Indexes: `idx_evidence_user_concept_time (user_id, concept_id, created_at DESC)`, `idx_evidence_item_time (item_id, created_at DESC)`.

### 3.4 Learner State, Hypotheses, Retention, PDFs & Passports
- **`user_concept_states`**:
  - `user_id UUID FK -> users(id) ON DELETE CASCADE`, `concept_id UUID FK -> concepts(id) ON DELETE CASCADE`, `PK (user_id, concept_id)`
  - `mastery_prob FLOAT NOT NULL CHECK (mastery_prob BETWEEN 0 AND 1)`
  - `epistemic_uncertainty FLOAT NOT NULL CHECK (epistemic_uncertainty BETWEEN 0 AND 1)`
  - `aleatoric_uncertainty FLOAT NULL CHECK (aleatoric_uncertainty BETWEEN 0 AND 1)`
  - `ci_lower FLOAT NOT NULL`, `ci_upper FLOAT NOT NULL`
  - `fragile_risk_score FLOAT NOT NULL DEFAULT 0.0 CHECK (fragile_risk_score BETWEEN 0 AND 1)`
  - `corroborated_fragile_count INT NOT NULL DEFAULT 0`
  - `knowledge_state TEXT NOT NULL CHECK (knowledge_state IN ('Verified Mastery','Fragile Mastery (High Risk)','Partial Understanding','Uncertain / Unassessed','At-Risk / Decaying','Practically Validated'))`
  - `stability_days FLOAT NOT NULL DEFAULT 7.0`, `last_evidence_at TIMESTAMPTZ NULL`, `practical_validated BOOLEAN NOT NULL DEFAULT FALSE`
  - `model_name TEXT NOT NULL`, `model_version TEXT NOT NULL`, `updated_at TIMESTAMPTZ NOT NULL`
- **`root_cause_hypotheses`**:
  - `id UUID PK`, `user_id UUID FK`, `target_concept_id UUID FK`, `candidate_ancestor_id UUID FK`, `rank_order INT`, `posterior_score FLOAT CHECK (0..1)`, `evidence_summary JSONB`, `status TEXT CHECK (status IN ('hypothesis','probe_in_progress','supported_by_probe','refuted_by_probe'))`, `created_at TIMESTAMPTZ`
- **`learning_interventions`** & **`retention_schedules`**:
  - `id UUID PK`, `user_id UUID FK`, `concept_id UUID FK`, `intervention_arm TEXT`, `is_randomized_assignment BOOLEAN DEFAULT FALSE`
  - `baseline_mastery FLOAT`, `immediate_post_score FLOAT NULL`, `due_7d_at TIMESTAMPTZ`, `retention_7d_score FLOAT NULL`, `due_21d_at TIMESTAMPTZ`, `retention_21d_score FLOAT NULL`, `status TEXT CHECK (status IN ('scheduled','due_7d','completed_7d','due_21d','completed_21d','missed'))`
- **`uploaded_documents`**:
  - `id UUID PK`, `user_id UUID FK -> users(id) ON DELETE CASCADE`, `original_filename TEXT`, `sanitized_storage_key TEXT UNIQUE`, `sha256_hex CHAR(64)`, `mime_type TEXT CHECK (mime_type = 'application/pdf')`, `byte_size INT CHECK (byte_size > 0 AND byte_size <= 26214400)`, `page_count INT`, `extraction_status TEXT`, `created_at TIMESTAMPTZ`
- **`knowledge_passports`** & **`passport_share_tokens`**:
  - `knowledge_passports`: `id UUID PK`, `user_id UUID FK`, `payload_json JSONB`, `payload_sha256 CHAR(64)`, `signature_alg TEXT`, `signature_b64 TEXT`, `signing_key_id TEXT`, `model_version TEXT`, `issued_at TIMESTAMPTZ`, `revoked_at TIMESTAMPTZ NULL`
  - `passport_share_tokens`: `id UUID PK`, `passport_id UUID FK -> knowledge_passports(id) ON DELETE CASCADE`, `user_id UUID FK`, `token_hash CHAR(64) UNIQUE`, `expires_at TIMESTAMPTZ NULL`, `revoked_at TIMESTAMPTZ NULL`, `created_at TIMESTAMPTZ`
- **`code_submissions`** & **`model_evaluation_runs`**: track sandbox provenance/limits and MLflow-synced model benchmarks.

### 3.5 Row-Level Security (RLS) Policy Template
Applied to every tenant-owned table (`user_goals`, `diagnostic_sessions`, `evidence_events`, `user_concept_states`, `root_cause_hypotheses`, `learning_interventions`, `retention_schedules`, `uploaded_documents`, `knowledge_passports`, `passport_share_tokens`, `code_submissions`):
```sql
ALTER TABLE evidence_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE evidence_events FORCE ROW LEVEL SECURITY;

CREATE POLICY tenant_isolation_evidence ON evidence_events
    USING (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid)
    WITH CHECK (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid);
```
For hybrid tables (`concepts`, `concept_edges`):
```sql
ALTER TABLE concept_edges ENABLE ROW LEVEL SECURITY;
ALTER TABLE concept_edges FORCE ROW LEVEL SECURITY;

CREATE POLICY concept_edges_read ON concept_edges FOR SELECT
    USING (user_id IS NULL OR user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid);

CREATE POLICY concept_edges_write ON concept_edges FOR ALL
    USING (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid)
    WITH CHECK (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid);
```

---

## 4. Exact Mathematical Formulations

### 4.1 Mastery Probability $P(L)$, Epistemic Uncertainty $U_{\text{epi}}$, and Aleatoric Uncertainty $U_{\text{ale}}$
1. **Sequential BKT Posterior Update (Always-Available Baseline):**
   Given prior $P(L_{t-1})$ (initialized from onboarding self-assessment weighted weakly at equivalent sample size $n_0 = 0.5$, or graph transfer prior), slip $s \in (0, 0.4)$, guess $g \in (0, 0.4)$, and transition $t \in [0, 0.5]$:
   $$P(L_{t-1} \mid y_t = 1) = \frac{P(L_{t-1})(1 - s)}{P(L_{t-1})(1 - s) + (1 - P(L_{t-1})) g}$$
   $$P(L_{t-1} \mid y_t = 0) = \frac{P(L_{t-1}) s}{P(L_{t-1}) s + (1 - P(L_{t-1}))(1 - g)}$$
   $$P(L_t) = P(L_{t-1} \mid y_t) + (1 - P(L_{t-1} \mid y_t)) \cdot t$$
   With temporal forgetting between observations ($\Delta t$ days) using concept stability $S_c$:
   $$P(L_{\text{decayed}}) = P(L_0) + (P(L_t) - P(L_0)) \exp\left(-\frac{\Delta t}{S_c}\right)$$
2. **Epistemic Uncertainty $U_{\text{epi}}(c) \in [0, 1]$ (Evidence-Driven, Never 1-Item Mastery):**
   Let each evidence event $i \in \mathcal{E}_c$ have recency weight $\rho_i = \exp(-\Delta t_i / \tau_{\text{rec}})$ ($\tau_{\text{rec}} = 45$ days) and discrimination weight $\alpha_i = \text{clip}(a_i, 0.5, 2.0)$ ($1.0$ if 2PL IRT is not yet calibrated). Effective sample size and weighted successes:
   $$n_{\text{eff}} = \sum_{i \in \mathcal{E}_c} \rho_i \alpha_i, \qquad k_{\text{eff}} = \sum_{i \in \mathcal{E}_c} \rho_i \alpha_i y_i$$
   Compute the 95% **Wilson score interval** $[\text{CI}_{\text{lo}}, \text{CI}_{\text{hi}}]$ for $\hat{p} = \frac{k_{\text{eff}}}{n_{\text{eff}}}$ (with $z = 1.96$; if $n_{\text{eff}} = 0$, $[\text{CI}_{\text{lo}}, \text{CI}_{\text{hi}}] = [0, 1]$):
   $$\text{CI}_{\text{lo, hi}} = \frac{\hat{p} + \frac{z^2}{2 n_{\text{eff}}} \pm z \sqrt{\frac{\hat{p}(1 - \hat{p})}{n_{\text{eff}}} + \frac{z^2}{4 n_{\text{eff}}^2}}}{1 + \frac{z^2}{n_{\text{eff}}}}$$
   $$U_{\text{epi}}(c) = \text{clip}(\text{CI}_{\text{hi}} - \text{CI}_{\text{lo}}, 0, 1)$$
   When a user answers only 1 question correctly ($n_{\text{eff}} = 1.0, k_{\text{eff}} = 1.0$), the Wilson width is $0.793 \implies U_{\text{epi}}(c) \approx 0.79$, strictly blocking `Verified Mastery`.
3. **Aleatoric Uncertainty $U_{\text{ale}}$ (When Data-Gated 2PL IRT / Probabilistic Classifier Active):**
   Using Laplace/posterior samples $\theta \sim q(\theta \mid \mathcal{E})$ over learner latent ability:
   $$U_{\text{ale}}(c, j) = \mathbb{E}_{q(\theta)}[p_j(\theta)(1 - p_j(\theta))], \qquad \text{Total Predictive Variance} = U_{\text{ale}} + \text{Var}_{q(\theta)}(p_j(\theta))$$
4. **Knowledge State Classification:**
   - `Uncertain / Unassessed`: $n_{\text{eff}} < 1.5$ or $U_{\text{epi}}(c) > 0.55$
   - `Fragile Mastery (High Risk)`: $R_{\text{fragile}}(c) \ge 0.60$ AND `corroborated_fragile_count` $\ge 2$
   - `At-Risk / Decaying`: $P(L_{\text{decayed}}) < 0.65$ after previously reaching $\ge 0.70$, OR overdue retention check
   - `Practically Validated`: $P(L_c) \ge 0.80$, $U_{\text{epi}}(c) \le 0.35$, $R_{\text{fragile}}(c) < 0.40$, AND `practical_validated = TRUE` (passed server sandbox / rubric lab)
   - `Verified Mastery`: $P(L_c) \ge 0.80$, $U_{\text{epi}}(c) \le 0.35$, $R_{\text{fragile}}(c) < 0.40$
   - `Partial Understanding`: all other assessed states.

### 4.2 Latency-Normalized Calibrated Fragile Mastery Risk $R_{\text{fragile}} \in [0, 1]$
For event $i$ on item $j$ (format $f$, difficulty $b_j$, baseline log-median $\ln \tilde{T}_{f, b_j}$, log-IQR scale $\sigma_{f, b_j}$):
1. **Normalized Log-Latency Z-Score:**
   $$z_{\text{lat}, i} = \frac{\ln(\max(T_i, 150)) - \ln(\tilde{T}_{f, b_j})}{\max(\sigma_{f, b_j}, 0.25)}$$
2. **Context-Conditioned Signals (avoiding naive fast=guess / slow=deep rules):**
   - *Overconfident Error Signal:* $m_i = \max(0, c_i - y_i)$ (e.g., $c_i = 0.90, y_i = 0 \implies m_i = 0.90$)
   - *Lucky / Unsure Success Signal:* $u_i = y_i \cdot \max(0, 0.55 - c_i) / 0.55$
   - *Misconception Distractor Hit:* $d_i \in \{0, 1\}$ (1 if selected a misconception-tagged distractor)
   - *Difficulty-Conditioned Speed Anomaly:*
     - Fast implausible success on hard item ($b_j > 0.5, y_i = 1, z_{\text{lat}, i} < -1.5, c_i < 0.75$): $a_{\text{lat}, i} = \text{clip}((-z_{\text{lat}, i} - 1.5)/1.5, 0, 1)$
     - High-effort struggle on correct answer ($y_i = 1, z_{\text{lat}, i} > 1.8, c_i < 0.65$): $a_{\text{lat}, i} = 0.5 \cdot \text{clip}((z_{\text{lat}, i} - 1.8)/2.0, 0, 1)$
     - Otherwise $a_{\text{lat}, i} = 0$ (fast confident fluency on easy/medium items is **not** penalized; slow careful coding/SQL is **not** falsely rewarded or penalized without low confidence).
3. **Item-Level Fragility Signal & Concept Aggregation:**
   $$r_i = \text{clip}(0.40\, m_i + 0.25\, d_i + 0.20\, u_i + 0.15\, a_{\text{lat}, i}, 0, 1)$$
   Aggregated via recency-weighted exponential moving average over $\mathcal{E}_c$, plus delayed-retention drop $\delta_{\text{ret}, c} = \max(0, P_{\text{post}} - P_{\text{delayed}})$:
   $$R_{\text{fragile}}(c) = \text{clip}\left(0.80 \, \bar{r}_c + 0.20 \, \delta_{\text{ret}, c}, 0, 1\right)$$
   **Corroboration Gate:** A concept transitions to `Fragile Mastery (High Risk)` only when $R_{\text{fragile}}(c) \ge 0.60$ AND at least 2 distinct corroborating events have $r_i \ge 0.45$ (or 1 event + delayed retention drop $\ge 0.25$).

### 4.3 Probabilistic Root-Cause Ranking (Hypothesis-Labeled)
Given a struggling target concept $c^*$ and its verified prerequisite ancestor subgraph $\mathcal{A}(c^*)$ (using only `curated_verified` or human-`accepted`/`edited` edges; never unreviewed `pdf_candidate` edges):
1. **Ancestor Deficiency Score:**
   $$D(u) = \text{clip}\Big((1 - P(L_u)) \cdot (0.5 + 0.5 \, U_{\text{epi}}(u)) + 0.35 \, R_{\text{fragile}}(u), \; 0, \; 1\Big)$$
2. **Topological Path Attenuation** (with $\gamma = 0.75$ per hop):
   $$T(u \to c^*) = \max_{\text{directed path } \pi: u \rightsquigarrow c^*} \prod_{(x, y) \in \pi} (\gamma \cdot w_{x \to y})$$
3. **Normalized Hypothesis Posterior Score:**
   $$H(u \mid c^*) = \frac{D(u) \cdot T(u \to c^*)}{\sum_{v \in \mathcal{A}(c^*)} D(v) \cdot T(v \to c^*) + 10^{-8}}$$
Top-3 ancestors are emitted as **Hypotheses** (`status = 'hypothesis'`) and trigger an optional **2-Question Diagnostic Probe** on rank #1 to test the hypothesis.

### 4.4 Normalized `[0, 1]` Blast-Radius Priority Heuristic
Explicitly surfaced as a **decision-support heuristic**, not a guaranteed learning ROI. For each candidate concept $c$ in the user's goal scope:
1. **Downstream Unlock $D_{\text{unlock}}(c) \in [0, 1]$:** Let $\mathcal{D}(c)$ be unmastered ($P(L_v) < 0.80$) concepts reachable from $c$ via verified edges with distance $d(c, v) \ge 1$.
   $$U_{\text{raw}}(c) = \sum_{v \in \mathcal{D}(c)} (1 - P(L_v)) \cdot 0.75^{d(c, v) - 1}, \qquad D_{\text{unlock}}(c) = \frac{U_{\text{raw}}(c)}{\max_{k} U_{\text{raw}}(k) + 10^{-8}}$$
2. **Deficiency & Fragility Gap $G(c) \in [0, 1]$:** $G(c) = \text{clip}((1 - P(L_c)) + 0.35 \, R_{\text{fragile}}(c), 0, 1)$.
3. **Role Relevance $R_{\text{role}}(c) \in [0, 1]$:** Importance weight of $c$ in the selected target role (or normalized centrality if no role selected).
4. **Prerequisite Readiness $Q_{\text{ready}}(c) \in [0, 1]$:** Mean $P(L_p)$ across direct parents $p \in \text{Pa}(c)$ ($1.0$ if root concept).
5. **Inverse Effort Score $E_{\text{inv}}(c) \in [0, 1]$:** Using midpoint $\bar{E}_c = \frac{1}{2}(E_{\text{low}, c} + E_{\text{high}, c})$, min-max normalized across candidate set: $E_{\text{inv}}(c) = 1 - \frac{\bar{E}_c - E_{\min}}{E_{\max} - E_{\min} + 10^{-8}}$.

**Composite Priority Score:**
$$\text{Priority}(c) = 0.30\, D_{\text{unlock}}(c) + 0.25\, G(c) + 0.20\, R_{\text{role}}(c) + 0.15\, Q_{\text{ready}}(c) + 0.10\, E_{\text{inv}}(c) \in [0, 1]$$

---

## 5. Dataset Licensing, Data-Sufficiency Gates & Leakage Prevention

### 5.1 Public Benchmark Datasets & Licenses
| Dataset | Intended Use in `ml_pipeline/` | License / Terms | Domain-Gap Limitation |
| :--- | :--- | :--- | :--- |
| **ASSISTments (2009–2010 / 2012–2013 / 2017)** | Sequential BKT/IRT/DKT pipeline validation & calibration curves | Public academic research dataset (ASSISTments Research Terms; non-commercial attribution) | K-12 math problem sets; shorter single-skill items than adult coding/ML diagnostics |
| **EdNet / Riiid! Answer Correctness** | Large-scale sequence modeling & latency-feature benchmarking | EdNet CC BY-NC 4.0 (non-commercial research; Kaggle competition data subject to competition rules) | TOEIC English test-prep MCQs; response times reflect test-taking rather than engineering labs |
| **PSLC DataShop (CMU)** | Knowledge-component curve fitting & transfer ablations | Per-dataset DataShop Researcher Agreement & IRB/attribution terms | Academic CS/math/language tutors; requires explicit researcher download (never bundled in repo) |

> **Policy:** Raw external datasets are **never** committed to the repository. `ml_pipeline/datasets/` provides documented download/verification scripts plus synthetic schema-compatible benchmark generators for reproducible CI tests.

### 5.2 Data-Sufficiency Gates & Fallbacks
| Model | Activation Threshold | Fallback When Threshold Unmet |
| :--- | :--- | :--- |
| **BKT + Beta-Wilson** | Always active ($N \ge 0$) | None (baseline model) |
| **Logistic Regression** | $N_{\text{events}} \ge 500$, $N_{\text{learners}} \ge 30$ | BKT + Beta-Wilson |
| **XGBoost Predictor** | $N_{\text{events}} \ge 1{,}500$, $N_{\text{learners}} \ge 50$ | Logistic Regression or BKT |
| **2PL IRT Calibration** | $N_{\text{items}} \ge 20$, $n_{\text{resp/item}} \ge 30$, $N_{\text{learners}} \ge 100$, Hessian SE convergence | 1PL fixed discrimination ($a_j = 1.0$) + expert difficulty prior $b_j$ |
| **PyTorch DKT / Graph-Aware** | $N_{\text{learners}} \ge 500$, $N_{\text{events}} \ge 10{,}000$, median seq len $\ge 15$, $\Delta \text{AUC}_{\text{val}} > 0.01$ vs XGBoost | XGBoost / BKT + Graph Propagation |

### 5.3 Leakage-Prevention Protocol
1. **Learner-Level Splits:** `StratifiedGroupKFold(groups=learner_id)` guarantees zero learner overlap between train, validation, and test splits.
2. **Temporal Ordering:** Within longitudinal / 7d–21d evaluations, train cutoffs precede test timestamps (`max(train_ts) < min(test_ts)`).
3. **Causal Prefix Feature Computation:** Rolling accuracy, item difficulty estimates, and latency normalization statistics are computed strictly inside the training fold (or strictly up to $t-1$).
4. **Automated Leakage Assertions:** CI test suite asserts disjoint `learner_id` sets and non-negative temporal gaps across all splits.

---

## 6. Exact Phase 2 File Tree

```text
lifeskill_AI/
├── FEATURE_STATUS.md
├── docs/
│   └── PHASE1_BLUEPRINT.md
├── docker-compose.yml
├── .github/
│   └── workflows/
│       └── ci.yml
├── backend/
│   ├── pyproject.toml
│   ├── alembic.ini
│   ├── alembic/
│   │   ├── env.py
│   │   └── versions/
│   │       └── 0001_initial_schema_rls.py
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py
│   │   ├── core/
│   │   │   ├── config.py
│   │   │   ├── logging.py
│   │   │   ├── security.py
│   │   │   └── database.py
│   │   ├── models/
│   │   │   ├── __init__.py
│   │   │   ├── user.py
│   │   │   ├── knowledge_graph.py
│   │   │   ├── assessment.py
│   │   │   ├── learner_state.py
│   │   │   └── governance.py
│   │   ├── schemas/
│   │   │   ├── auth.py
│   │   │   ├── graph.py
│   │   │   └── common.py
│   │   ├── api/
│   │   │   ├── deps.py
│   │   │   └── v1/
│   │   │       ├── router.py
│   │   │       ├── health.py
│   │       │       ├── auth.py
│   │       │       └── graph.py
│   │   ├── services/
│   │   │   ├── auth_service.py
│   │   │   └── graph_service.py
│   │   └── seed/
│   │       ├── seed_data.py
│   │       ├── concepts_70.json
│   │       └── items_seed.json
│   └── tests/
│       ├── conftest.py
│       ├── test_health.py
│       ├── test_auth_rls.py
│       └── test_seed_graph.py
└── frontend/
    ├── package.json
    ├── tsconfig.json
    ├── vite.config.ts
    ├── tailwind.config.ts
    ├── postcss.config.js
    ├── index.html
    └── src/
        ├── main.tsx
        ├── App.tsx
        ├── index.css
        ├── lib/
        │   ├── api.ts
        │   └── utils.ts
        ├── contexts/
        │   ├── AuthContext.tsx
        │   └── ThemeContext.tsx
        ├── components/
        │   ├── ui/
        │   │   ├── Button.tsx
        │   │   ├── Card.tsx
        │   │   ├── Badge.tsx
        │   │   └── Skeleton.tsx
        │   └── layout/
        │       ├── AppShell.tsx
        │       ├── Sidebar.tsx
        │       └── TopBar.tsx
        └── pages/
            ├── LandingPage.tsx
            └── PlaceholderPage.tsx
```
