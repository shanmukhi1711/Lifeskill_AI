"""Initial normalized schema, provenance constraints, and PostgreSQL RLS policies.

Revision ID: 0001_initial_schema_rls
Revises:
Create Date: 2026-12-10
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0001_initial_schema_rls"
down_revision = None
branch_labels = None
depends_on = None

TENANT_ISOLATED_TABLES = [
    "user_goals",
    "diagnostic_sessions",
    "evidence_events",
    "user_concept_states",
    "root_cause_hypotheses",
    "learning_interventions",
    "retention_schedules",
    "uploaded_documents",
    "knowledge_passports",
    "passport_share_tokens",
    "code_submissions",
]

HYBRID_TABLES = ["concepts", "concept_edges"]


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'lifeskill_app') THEN
                CREATE ROLE lifeskill_app LOGIN PASSWORD 'lifeskill_app_dev' NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
            END IF;
        END
        $$;
        """
    )

    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("email", sa.String(320), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(512), nullable=False),
        sa.Column("display_name", sa.String(120), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "domains",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("slug", sa.String(80), nullable=False, unique=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("display_order", sa.Integer(), nullable=False, server_default="0"),
    )

    op.create_table(
        "target_roles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("slug", sa.String(80), nullable=False, unique=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
    )

    op.create_table(
        "user_goals",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("target_role_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("target_roles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("experience_level", sa.String(32), nullable=False, server_default="intermediate"),
        sa.Column("weekly_minutes_budget", sa.Integer(), nullable=False, server_default="300"),
        sa.Column("target_deadline", sa.Date(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.CheckConstraint("experience_level IN ('beginner','intermediate','advanced','career_switcher')", name="ck_user_goals_experience_level"),
        sa.CheckConstraint("weekly_minutes_budget BETWEEN 30 AND 4200", name="ck_user_goals_weekly_minutes_budget"),
    )
    op.create_index("ix_user_goals_user_id", "user_goals", ["user_id"])

    op.create_table(
        "uploaded_documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("sanitized_storage_key", sa.String(512), nullable=False, unique=True),
        sa.Column("sha256_hex", sa.String(64), nullable=False),
        sa.Column("mime_type", sa.String(64), nullable=False, server_default="application/pdf"),
        sa.Column("byte_size", sa.Integer(), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column("extraction_status", sa.String(32), nullable=False, server_default="uploaded"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.CheckConstraint("mime_type = 'application/pdf'", name="ck_docs_mime_pdf"),
        sa.CheckConstraint("byte_size > 0 AND byte_size <= 26214400", name="ck_docs_byte_size"),
        sa.CheckConstraint("extraction_status IN ('uploaded','extracting','pending_review','reviewed','failed')", name="ck_docs_extraction_status"),
    )
    op.create_index("ix_uploaded_documents_user_id", "uploaded_documents", ["user_id"])

    op.create_table(
        "concepts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
        sa.Column("domain_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("domains.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("slug", sa.String(120), nullable=False),
        sa.Column("name", sa.String(180), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("difficulty_prior", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("est_minutes_low", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("est_minutes_high", sa.Integer(), nullable=False, server_default="60"),
        sa.Column("is_seed", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("source_document_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("uploaded_documents.id", ondelete="CASCADE"), nullable=True),
        sa.Column("source_page_start", sa.Integer(), nullable=True),
        sa.Column("source_page_end", sa.Integer(), nullable=True),
        sa.Column("extraction_confidence", sa.Float(), nullable=True),
        sa.Column("review_status", sa.String(32), nullable=False, server_default="curated_verified"),
        sa.CheckConstraint("difficulty_prior BETWEEN -4.0 AND 4.0", name="ck_concepts_difficulty_prior"),
        sa.CheckConstraint("est_minutes_low > 0", name="ck_concepts_est_minutes_low"),
        sa.CheckConstraint("est_minutes_high >= est_minutes_low", name="ck_concepts_est_minutes_high"),
        sa.CheckConstraint("extraction_confidence IS NULL OR (extraction_confidence >= 0.0 AND extraction_confidence <= 1.0)", name="ck_concepts_extraction_confidence"),
        sa.CheckConstraint("review_status IN ('curated_verified','pending_review','accepted','edited','rejected')", name="ck_concepts_review_status"),
        sa.CheckConstraint("(is_seed = TRUE AND user_id IS NULL AND review_status = 'curated_verified') OR (is_seed = FALSE AND user_id IS NOT NULL)", name="ck_concepts_seed_vs_user_provenance"),
    )
    op.create_index("idx_concepts_domain", "concepts", ["domain_id"])
    op.create_index("idx_concepts_user_status", "concepts", ["user_id", "review_status"])
    op.execute(
        "CREATE UNIQUE INDEX uq_concepts_scope_slug ON concepts "
        "(COALESCE(user_id, '00000000-0000-0000-0000-000000000000'::uuid), slug)"
    )

    op.create_table(
        "concept_edges",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
        sa.Column("source_concept_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("target_concept_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("edge_kind", sa.String(40), nullable=False, server_default="expert_prerequisite"),
        sa.Column("causal_assumption_doc", sa.Text(), nullable=True),
        sa.Column("weight", sa.Float(), nullable=False, server_default="1.0"),
        sa.Column("extraction_confidence", sa.Float(), nullable=True),
        sa.Column("source_document_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("uploaded_documents.id", ondelete="CASCADE"), nullable=True),
        sa.Column("source_page", sa.Integer(), nullable=True),
        sa.Column("source_quote", sa.Text(), nullable=True),
        sa.Column("review_status", sa.String(32), nullable=False, server_default="curated_verified"),
        sa.CheckConstraint("source_concept_id <> target_concept_id", name="ck_edges_no_self_loop"),
        sa.CheckConstraint("edge_kind IN ('expert_prerequisite','statistical_dependency','transfer_link','pdf_candidate','validated_causal')", name="ck_edges_kind"),
        sa.CheckConstraint("edge_kind <> 'validated_causal' OR causal_assumption_doc IS NOT NULL", name="ck_edges_causal_requires_assumptions"),
        sa.CheckConstraint("weight >= 0.0 AND weight <= 1.0", name="ck_edges_weight"),
        sa.CheckConstraint("extraction_confidence IS NULL OR (extraction_confidence >= 0.0 AND extraction_confidence <= 1.0)", name="ck_edges_extraction_confidence"),
        sa.CheckConstraint("review_status IN ('curated_verified','pending_review','accepted','edited','rejected')", name="ck_edges_review_status"),
        sa.CheckConstraint("edge_kind = 'pdf_candidate' OR review_status <> 'pending_review'", name="ck_edges_only_pdf_pending"),
    )
    op.create_index("idx_edges_source", "concept_edges", ["source_concept_id"])
    op.create_index("idx_edges_target", "concept_edges", ["target_concept_id"])
    op.create_index("idx_edges_user_status", "concept_edges", ["user_id", "review_status"])
    op.execute(
        "CREATE UNIQUE INDEX uq_edges_scope_tuple ON concept_edges "
        "(COALESCE(user_id, '00000000-0000-0000-0000-000000000000'::uuid), source_concept_id, target_concept_id, edge_kind)"
    )

    op.create_table(
        "role_concept_requirements",
        sa.Column("role_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("target_roles.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("concept_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("concepts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("required_mastery", sa.Float(), nullable=False, server_default="0.75"),
        sa.Column("importance_weight", sa.Float(), nullable=False, server_default="0.8"),
        sa.CheckConstraint("required_mastery >= 0.0 AND required_mastery <= 1.0", name="ck_role_req_mastery"),
        sa.CheckConstraint("importance_weight >= 0.0 AND importance_weight <= 1.0", name="ck_role_req_weight"),
    )

    op.create_table(
        "assessment_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("concept_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("item_format", sa.String(32), nullable=False),
        sa.Column("prompt_md", sa.Text(), nullable=False),
        sa.Column("options_json", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("answer_key_json", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("misconception_distractors_json", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("difficulty_b", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("discrimination_a", sa.Float(), nullable=True),
        sa.Column("guess_c", sa.Float(), nullable=False, server_default="0.25"),
        sa.Column("median_latency_ms", sa.Integer(), nullable=False, server_default="45000"),
        sa.Column("latency_iqr_log", sa.Float(), nullable=False, server_default="0.55"),
        sa.Column("calibration_sample_n", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("irt_calibrated", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.CheckConstraint("item_format IN ('mcq','multi_select','code','sql','debugging','numerical','scenario')", name="ck_items_format"),
        sa.CheckConstraint("median_latency_ms > 0", name="ck_items_median_latency"),
        sa.CheckConstraint("calibration_sample_n >= 0", name="ck_items_sample_n"),
    )
    op.create_index("ix_assessment_items_concept_id", "assessment_items", ["concept_id"])

    op.create_table(
        "diagnostic_sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("session_kind", sa.String(32), nullable=False),
        sa.Column("target_concept_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("concepts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("model_version", sa.String(64), nullable=False, server_default="bkt-v1"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("session_kind IN ('onboarding','adaptive_diagnose','root_cause_probe','retention_7d','retention_21d','practice')", name="ck_sessions_kind"),
    )
    op.create_index("ix_diagnostic_sessions_user_id", "diagnostic_sessions", ["user_id"])

    op.create_table(
        "evidence_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("session_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("diagnostic_sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("item_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("assessment_items.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("concept_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("is_correct", sa.Boolean(), nullable=False),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("response_latency_ms", sa.Integer(), nullable=False),
        sa.Column("self_confidence", sa.Float(), nullable=False),
        sa.Column("selected_distractor_tag", sa.String(120), nullable=True),
        sa.Column("execution_provenance", sa.String(32), nullable=False, server_default="declarative_grader"),
        sa.Column("question_selection_reason", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.CheckConstraint("score >= 0.0 AND score <= 1.0", name="ck_evidence_score"),
        sa.CheckConstraint("response_latency_ms >= 0", name="ck_evidence_latency"),
        sa.CheckConstraint("self_confidence >= 0.0 AND self_confidence <= 1.0", name="ck_evidence_confidence"),
        sa.CheckConstraint("execution_provenance IN ('server_sandbox','client_pyodide_wasm','client_sqlite_wasm','declarative_grader')", name="ck_evidence_exec_provenance"),
    )
    op.create_index("idx_evidence_user_concept_time", "evidence_events", ["user_id", "concept_id", "created_at"])
    op.create_index("idx_evidence_item_time", "evidence_events", ["item_id", "created_at"])

    op.create_table(
        "user_concept_states",
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("concept_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("concepts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("mastery_prob", sa.Float(), nullable=False, server_default="0.35"),
        sa.Column("epistemic_uncertainty", sa.Float(), nullable=False, server_default="1.0"),
        sa.Column("aleatoric_uncertainty", sa.Float(), nullable=True),
        sa.Column("ci_lower", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("ci_upper", sa.Float(), nullable=False, server_default="1.0"),
        sa.Column("fragile_risk_score", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("corroborated_fragile_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("knowledge_state", sa.String(40), nullable=False, server_default="Uncertain / Unassessed"),
        sa.Column("stability_days", sa.Float(), nullable=False, server_default="7.0"),
        sa.Column("last_evidence_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("practical_validated", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("model_name", sa.String(64), nullable=False, server_default="bkt_wilson"),
        sa.Column("model_version", sa.String(64), nullable=False, server_default="0.2.0"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.CheckConstraint("mastery_prob >= 0.0 AND mastery_prob <= 1.0", name="ck_ucs_mastery"),
        sa.CheckConstraint("epistemic_uncertainty >= 0.0 AND epistemic_uncertainty <= 1.0", name="ck_ucs_epistemic_unc"),
        sa.CheckConstraint("aleatoric_uncertainty IS NULL OR (aleatoric_uncertainty >= 0.0 AND aleatoric_uncertainty <= 1.0)", name="ck_ucs_aleatoric_unc"),
        sa.CheckConstraint("fragile_risk_score >= 0.0 AND fragile_risk_score <= 1.0", name="ck_ucs_fragile"),
        sa.CheckConstraint("corroborated_fragile_count >= 0", name="ck_ucs_fragile_count"),
        sa.CheckConstraint("knowledge_state IN ('Verified Mastery','Fragile Mastery (High Risk)','Partial Understanding','Uncertain / Unassessed','At-Risk / Decaying','Practically Validated')", name="ck_ucs_knowledge_state"),
    )

    op.create_table(
        "root_cause_hypotheses",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("target_concept_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("candidate_ancestor_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("rank_order", sa.Integer(), nullable=False),
        sa.Column("posterior_score", sa.Float(), nullable=False),
        sa.Column("evidence_summary", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("status", sa.String(32), nullable=False, server_default="hypothesis"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.CheckConstraint("posterior_score >= 0.0 AND posterior_score <= 1.0", name="ck_rc_posterior"),
        sa.CheckConstraint("status IN ('hypothesis','probe_in_progress','supported_by_probe','refuted_by_probe')", name="ck_rc_status"),
    )
    op.create_index("ix_root_cause_hypotheses_user_id", "root_cause_hypotheses", ["user_id"])

    op.create_table(
        "learning_interventions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("concept_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("intervention_arm", sa.String(64), nullable=False, server_default="primary_guided"),
        sa.Column("is_randomized_assignment", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("baseline_mastery", sa.Float(), nullable=False),
        sa.Column("immediate_post_score", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_learning_interventions_user_id", "learning_interventions", ["user_id"])

    op.create_table(
        "retention_schedules",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("intervention_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("learning_interventions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("concept_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("concepts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("due_7d_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("retention_7d_score", sa.Float(), nullable=True),
        sa.Column("due_21d_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("retention_21d_score", sa.Float(), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="scheduled"),
        sa.CheckConstraint("status IN ('scheduled','due_7d','completed_7d','due_21d','completed_21d','missed')", name="ck_ret_status"),
    )
    op.create_index("ix_retention_schedules_user_id", "retention_schedules", ["user_id"])

    op.create_table(
        "knowledge_passports",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("payload_json", postgresql.JSONB(), nullable=False),
        sa.Column("payload_sha256", sa.String(64), nullable=False),
        sa.Column("signature_alg", sa.String(32), nullable=False, server_default="Ed25519"),
        sa.Column("signature_b64", sa.Text(), nullable=False),
        sa.Column("signing_key_id", sa.String(64), nullable=False),
        sa.Column("model_version", sa.String(64), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_knowledge_passports_user_id", "knowledge_passports", ["user_id"])

    op.create_table(
        "passport_share_tokens",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("passport_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("knowledge_passports.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_passport_share_tokens_user_id", "passport_share_tokens", ["user_id"])

    op.create_table(
        "code_submissions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("item_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("assessment_items.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("execution_mode", sa.String(32), nullable=False),
        sa.Column("code_sha256", sa.String(64), nullable=False),
        sa.Column("passed_tests", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_tests", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("runtime_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("memory_kb", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.CheckConstraint("execution_mode IN ('server_container','client_pyodide_wasm','client_sqlite_wasm')", name="ck_code_sub_mode"),
    )
    op.create_index("ix_code_submissions_user_id", "code_submissions", ["user_id"])

    op.create_table(
        "model_evaluation_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("model_name", sa.String(80), nullable=False),
        sa.Column("split_strategy", sa.String(80), nullable=False),
        sa.Column("dataset_name", sa.String(120), nullable=False),
        sa.Column("sample_size", sa.Integer(), nullable=False),
        sa.Column("roc_auc", sa.Float(), nullable=True),
        sa.Column("pr_auc", sa.Float(), nullable=True),
        sa.Column("log_loss", sa.Float(), nullable=True),
        sa.Column("brier_score", sa.Float(), nullable=True),
        sa.Column("ece", sa.Float(), nullable=True),
        sa.Column("precision_at_k", sa.Float(), nullable=True),
        sa.Column("ndcg_at_k", sa.Float(), nullable=True),
        sa.Column("is_transfer_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("artifact_uri", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )

    # Enable & force PostgreSQL Row-Level Security on tenant-owned tables
    for table in TENANT_ISOLATED_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY;")
        op.execute(
            f"""
            CREATE POLICY tenant_isolation_{table} ON {table}
                USING (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid)
                WITH CHECK (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid);
            """
        )

    # Hybrid seed + private user tables
    for table in HYBRID_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY;")
        op.execute(
            f"""
            CREATE POLICY {table}_read_policy ON {table}
                FOR SELECT
                USING (
                    user_id IS NULL
                    OR user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                );
            """
        )
        op.execute(
            f"""
            CREATE POLICY {table}_write_policy ON {table}
                FOR ALL
                USING (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid)
                WITH CHECK (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid);
            """
        )

    # Scoped non-PII public verification function for Knowledge Passports
    op.execute(
        """
        CREATE OR REPLACE FUNCTION verify_passport_token(p_token_hash text)
        RETURNS TABLE (
            passport_id uuid,
            payload_json jsonb,
            payload_sha256 varchar(64),
            signature_alg varchar(32),
            signature_b64 text,
            signing_key_id varchar(64),
            model_version varchar(64),
            issued_at timestamptz,
            is_revoked boolean
        )
        LANGUAGE sql
        SECURITY DEFINER
        SET search_path = public
        AS $$
            SELECT
                kp.id AS passport_id,
                kp.payload_json,
                kp.payload_sha256,
                kp.signature_alg,
                kp.signature_b64,
                kp.signing_key_id,
                kp.model_version,
                kp.issued_at,
                (kp.revoked_at IS NOT NULL OR pst.revoked_at IS NOT NULL) AS is_revoked
            FROM passport_share_tokens pst
            JOIN knowledge_passports kp ON kp.id = pst.passport_id
            WHERE pst.token_hash = p_token_hash
              AND (pst.expires_at IS NULL OR pst.expires_at > now());
        $$;
        """
    )

    op.execute("GRANT USAGE ON SCHEMA public TO lifeskill_app;")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO lifeskill_app;")
    op.execute("GRANT EXECUTE ON FUNCTION verify_passport_token(text) TO lifeskill_app;")


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS verify_passport_token(text);")

    for table in HYBRID_TABLES:
        op.execute(f"DROP POLICY IF EXISTS {table}_write_policy ON {table};")
        op.execute(f"DROP POLICY IF EXISTS {table}_read_policy ON {table};")

    for table in TENANT_ISOLATED_TABLES:
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation_{table} ON {table};")

    for table in [
        "model_evaluation_runs",
        "code_submissions",
        "passport_share_tokens",
        "knowledge_passports",
        "retention_schedules",
        "learning_interventions",
        "root_cause_hypotheses",
        "user_concept_states",
        "evidence_events",
        "diagnostic_sessions",
        "assessment_items",
        "role_concept_requirements",
        "concept_edges",
        "concepts",
        "uploaded_documents",
        "user_goals",
        "target_roles",
        "domains",
        "users",
    ]:
        op.drop_table(table)
