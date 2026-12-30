"""Attachments an agent made for its answer, next to those a person sent (spec FI-01)."""

import sqlalchemy as sa
from alembic import op

revision = "b8d1f4a63e27"
down_revision = "f5a9c2e7d640"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "message_attachments", sa.Column("made_by_agent", sa.Boolean(), server_default=sa.false(), nullable=False)
    )


def downgrade() -> None:
    op.drop_column("message_attachments", "made_by_agent")
