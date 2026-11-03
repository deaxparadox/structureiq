"""Replace file_path/original_filename with pdf_path/dwg_path pairs

Revision ID: 003
Revises: 002
Create Date: 2026-11-02
"""
from alembic import op
import sqlalchemy as sa

revision = "003"
down_revision = "002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("projects", sa.Column("pdf_path", sa.String(), nullable=True))
    op.add_column("projects", sa.Column("pdf_filename", sa.String(), nullable=True))
    op.add_column("projects", sa.Column("dwg_path", sa.String(), nullable=True))
    op.add_column("projects", sa.Column("dwg_filename", sa.String(), nullable=True))

    bind = op.get_bind()
    bind.execute(sa.text(
        "UPDATE projects SET pdf_path = file_path, pdf_filename = original_filename "
        "WHERE lower(original_filename) LIKE '%.pdf'"
    ))
    bind.execute(sa.text(
        "UPDATE projects SET dwg_path = file_path, dwg_filename = original_filename "
        "WHERE lower(original_filename) LIKE '%.dwg'"
    ))

    op.drop_column("projects", "file_path")
    op.drop_column("projects", "original_filename")


def downgrade() -> None:
    # Lossy for a combined-upload row (both pdf_path and dwg_path set): the single
    # old file_path/original_filename pair can only hold one file, so the second
    # UPDATE below clobbers the first and the PDF half's path is gone after downgrade.
    # Not fixable without losing information by construction -- pre-003, a project
    # could only ever reference one file. Acceptable since this is a down-migration
    # path (recovery/rollback), not a normal forward flow.
    op.add_column("projects", sa.Column("file_path", sa.String(), nullable=True))
    op.add_column("projects", sa.Column("original_filename", sa.String(), nullable=True))

    bind = op.get_bind()
    bind.execute(sa.text(
        "UPDATE projects SET file_path = pdf_path, original_filename = pdf_filename "
        "WHERE pdf_path IS NOT NULL"
    ))
    bind.execute(sa.text(
        "UPDATE projects SET file_path = dwg_path, original_filename = dwg_filename "
        "WHERE dwg_path IS NOT NULL"
    ))

    op.drop_column("projects", "pdf_path")
    op.drop_column("projects", "pdf_filename")
    op.drop_column("projects", "dwg_path")
    op.drop_column("projects", "dwg_filename")
