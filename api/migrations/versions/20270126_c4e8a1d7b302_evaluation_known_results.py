"""Cases with several inputs, the result of every step, and what people said about them (spec EV-06)."""

import sqlalchemy as sa
from alembic import op

from models.types import JSONColumn, LongText, StringUUID

revision = "c4e8a1d7b302"
down_revision = "b7d3f9c4a218"
branch_labels = None
depends_on = None

KNOWN = "evaluation_known_results"


def _json(name: str, empty: str) -> sa.Column:
    return sa.Column(name, JSONColumn(), server_default=sa.text(f"'{empty}'"), nullable=False)


def upgrade() -> None:
    op.add_column("evaluation_dataset_rows", _json("inputs", "{}"))
    op.add_column(
        "evaluation_runs", sa.Column("same_meaning", sa.Boolean(), server_default=sa.text("false"), nullable=False)
    )
    with op.batch_alter_table("evaluation_answers") as batch:
        batch.add_column(sa.Column("question_id", StringUUID(), nullable=True))
        batch.add_column(_json("inputs", "{}"))
        batch.add_column(_json("facts", "[]"))
        batch.add_column(_json("parts", "{}"))
        batch.add_column(sa.Column("outcome", sa.String(32), nullable=True))
        batch.add_column(sa.Column("outcome_by", sa.String(32), nullable=True))
        batch.add_column(sa.Column("outcome_step", sa.String(64), nullable=True))
        batch.add_column(sa.Column("outcome_reason", LongText(), server_default=sa.text("''"), nullable=False))
    op.create_table(
        KNOWN,
        sa.Column("workspace_id", StringUUID(), nullable=False),
        sa.Column("approach_id", StringUUID(), nullable=False),
        sa.Column("question_id", StringUUID(), nullable=False),
        sa.Column("step", sa.String(64), nullable=False),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("value", LongText(), nullable=False),
        sa.Column("good", sa.Boolean(), nullable=False),
        sa.Column("id", StringUUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(
            ["question_id"],
            ["evaluation_dataset_rows.id"],
            name=op.f(f"fk_{KNOWN}_question_id_evaluation_dataset_rows"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"], ["workspaces.id"], name=op.f(f"fk_{KNOWN}_workspace_id_workspaces"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{KNOWN}")),
        sa.UniqueConstraint(
            "approach_id", "question_id", "step", "digest", name=op.f(f"uq_{KNOWN}_approach_id_question_id_step_digest")
        ),
    )


def downgrade() -> None:
    op.drop_table(KNOWN)
    with op.batch_alter_table("evaluation_answers") as batch:
        for name in (
            *("outcome_reason", "outcome_step", "outcome_by", "outcome"),
            *("parts", "facts", "inputs", "question_id"),
        ):
            batch.drop_column(name)
    op.drop_column("evaluation_runs", "same_meaning")
    op.drop_column("evaluation_dataset_rows", "inputs")
