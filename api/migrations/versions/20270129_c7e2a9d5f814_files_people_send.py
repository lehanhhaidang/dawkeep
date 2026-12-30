"""Files people send for an agent to read: an agent's settings and the text of each file (spec FI-01)."""

import sqlalchemy as sa
from alembic import op

from models.types import LongText

revision = "c7e2a9d5f814"
down_revision = "b8d1f4a63e27"
branch_labels = None
depends_on = None

SETTINGS = (("max_documents", "3"), ("max_document_mb", "10"))


def upgrade() -> None:
    op.add_column("apps", sa.Column("document_input", sa.Boolean(), server_default=sa.false(), nullable=False))
    for name, default in SETTINGS:
        op.add_column("apps", sa.Column(name, sa.Integer(), server_default=default, nullable=False))
    op.add_column("chat_files", sa.Column("text", LongText(), nullable=True))


def downgrade() -> None:
    op.drop_column("chat_files", "text")
    for name, _ in reversed(SETTINGS):
        op.drop_column("apps", name)
    op.drop_column("apps", "document_input")
