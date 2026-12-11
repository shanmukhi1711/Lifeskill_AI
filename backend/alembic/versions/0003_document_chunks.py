"""Add document_page_chunks table with PostgreSQL RLS isolation.

Revision ID: 0003_document_chunks
Revises: 0002_eval_run_details
Create Date: 2026-12-11
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0003_document_chunks"
down_revision = "0002_eval_run_details"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "document_page_chunks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("uploaded_documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("text_excerpt", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_document_page_chunks_user_id", "document_page_chunks", ["user_id"])
    op.create_index("ix_document_page_chunks_document_id", "document_page_chunks", ["document_id"])

    op.execute("ALTER TABLE document_page_chunks ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE document_page_chunks FORCE ROW LEVEL SECURITY;")
    op.execute(
        """
        CREATE POLICY tenant_isolation_document_page_chunks ON document_page_chunks
            USING (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid)
            WITH CHECK (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid);
        """
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON document_page_chunks TO lifeskill_app;")


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS tenant_isolation_document_page_chunks ON document_page_chunks;")
    op.drop_table("document_page_chunks")
