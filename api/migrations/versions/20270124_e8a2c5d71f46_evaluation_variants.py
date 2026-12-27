"""Evaluations of workflows: a variant names what it asks, and an answer names the workflow run that gives it.

An evaluation belonged to one agent; now each of its variants names its own (spec EV-01).
"""

import json

import sqlalchemy as sa
from alembic import op

from models.column_lengths import NAME_LENGTH
from models.types import JSONColumn, StringUUID

revision = "e8a2c5d71f46"
down_revision = "d7b3f5a81c42"
branch_labels = None
depends_on = None

RUNS = sa.table(
    "evaluation_runs",
    sa.column("id", StringUUID),
    sa.column("app_id", StringUUID),
    sa.column("app_name", sa.String),
    sa.column("variants", JSONColumn),
)
DELETED_APP = "00000000-0000-0000-0000-000000000000"
"""The agent was deleted before the migration, so its id is not known any more."""


def upgrade() -> None:
    op.add_column(
        "evaluation_runs", sa.Column("snapshots", JSONColumn(), server_default=sa.text("'[]'"), nullable=False)
    )
    op.add_column("evaluation_answers", sa.Column("workflow_run_id", StringUUID(), nullable=True))
    op.add_column("evaluation_answers", sa.Column("asked_at", sa.DateTime(timezone=True), nullable=True))
    conn = op.get_bind()
    for row in conn.execute(sa.select(RUNS)).all():
        agent = {"kind": "agent", "app_id": str(row.app_id or DELETED_APP), "name": row.app_name}
        variants = [agent | variant for variant in _read(row.variants)]
        conn.execute(sa.update(RUNS).where(RUNS.c.id == row.id).values(variants=variants))
    with op.batch_alter_table("evaluation_runs") as batch:
        batch.drop_column("app_id")
        batch.drop_column("app_name")


def downgrade() -> None:
    """Evaluations that asked a workflow, more than one agent, or more than two variants cannot be told in the old
    form and are deleted."""
    op.add_column("evaluation_runs", sa.Column("app_id", StringUUID(), nullable=True))
    op.add_column("evaluation_runs", sa.Column("app_name", sa.String(NAME_LENGTH), server_default="", nullable=False))
    conn = op.get_bind()
    apps = {str(found) for found in conn.execute(sa.text("SELECT id FROM apps")).scalars()}
    for row in conn.execute(sa.select(RUNS)).all():
        variants = _read(row.variants)
        if len(variants) > 2 or len({(v["kind"], v.get("app_id")) for v in variants}) != 1 or "prompt" not in variants[0]:
            conn.execute(sa.delete(RUNS).where(RUNS.c.id == row.id))
            continue
        kept = [{key: v[key] for key in ("prompt", "provider", "model")} for v in variants]
        app_id = variants[0]["app_id"] if variants[0]["app_id"] in apps else None
        values = {"variants": kept, "app_id": app_id, "app_name": variants[0]["name"]}
        conn.execute(sa.update(RUNS).where(RUNS.c.id == row.id).values(**values))
    op.execute(sa.text("UPDATE evaluation_answers SET status = 'pending' WHERE status = 'asked'"))
    with op.batch_alter_table("evaluation_runs") as batch:
        batch.alter_column("app_name", server_default=None)
        batch.create_foreign_key(
            op.f("fk_evaluation_runs_app_id_apps"), "apps", ["app_id"], ["id"], ondelete="SET NULL"
        )
        batch.drop_column("snapshots")
    with op.batch_alter_table("evaluation_answers") as batch:
        batch.drop_column("asked_at")
        batch.drop_column("workflow_run_id")


def _read(variants: object) -> list[dict]:
    return json.loads(variants) if isinstance(variants, str) else list(variants)  # pyrefly: ignore[bad-argument-type]
