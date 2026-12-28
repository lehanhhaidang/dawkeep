"""Images in chat messages: an agent's settings and who uploaded each image (spec VI-01)."""

import sqlalchemy as sa
from alembic import op

from models.types import StringUUID

revision = "f5a9c2e7d640"
down_revision = "c4e8a1d7b302"
branch_labels = None
depends_on = None

TABLE = "chat_files"
SETTINGS = (("max_images", "3"), ("max_image_mb", "10"), ("remembered_images", "4"))


def upgrade() -> None:
    op.add_column("apps", sa.Column("image_input", sa.Boolean(), server_default=sa.false(), nullable=False))
    for name, default in SETTINGS:
        op.add_column("apps", sa.Column(name, sa.Integer(), server_default=default, nullable=False))
    op.create_table(
        TABLE,
        sa.Column("workspace_id", StringUUID(), nullable=False),
        sa.Column("file_id", StringUUID(), nullable=False),
        sa.Column("app_id", StringUUID(), nullable=False),
        sa.Column("deployment_id", StringUUID(), nullable=False),
        sa.Column("end_user_id", StringUUID(), nullable=False),
        sa.Column("id", StringUUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(
            ["workspace_id"], ["workspaces.id"], name=op.f(f"fk_{TABLE}_workspace_id_workspaces"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["file_id"], ["files.id"], name=op.f(f"fk_{TABLE}_file_id_files"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{TABLE}")),
        sa.UniqueConstraint("file_id", name=op.f(f"uq_{TABLE}_file_id")),
    )
    op.create_index(f"ix_{TABLE}_owner", TABLE, ["workspace_id", "deployment_id", "end_user_id"])
    op.create_index(f"ix_{TABLE}_created_at", TABLE, ["created_at"])


def downgrade() -> None:
    op.drop_table(TABLE)
    for name, _ in reversed(SETTINGS):
        op.drop_column("apps", name)
    op.drop_column("apps", "image_input")
