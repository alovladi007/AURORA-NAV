"""Add project-scoped GeoAntilles research notes with immutable evidence."""

import sqlalchemy as sa

from alembic import op

revision = "research_notes_20261231"
down_revision = "enum_labels_20261230"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "research_notes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "project_id",
            sa.Integer(),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "author_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column("author_name", sa.String(255), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("snapshot", sa.JSON(), nullable=False),
        sa.Column("snapshot_sha256", sa.String(64), nullable=False),
    )
    op.create_index("ix_research_notes_project_id_id", "research_notes", ["project_id", "id"])


def downgrade() -> None:
    op.drop_index("ix_research_notes_project_id_id", table_name="research_notes")
    op.drop_table("research_notes")
