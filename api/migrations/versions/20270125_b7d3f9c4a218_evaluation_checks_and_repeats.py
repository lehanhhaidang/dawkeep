"""Checks without a judge, what questions expect, repeated answers, and how sure a comparison is (specs EV-02 to EV-04)."""

import sqlalchemy as sa
from alembic import op

from models.types import JSONColumn

revision = "b7d3f9c4a218"
down_revision = "e8a2c5d71f46"
branch_labels = None
depends_on = None

ONCE, AGAIN = ["run_id", "position", "variant"], ["run_id", "position", "variant", "repeat"]


def _json(name: str, empty: str) -> sa.Column:
    return sa.Column(name, JSONColumn(), server_default=sa.text(f"'{empty}'"), nullable=False)


def _unique(columns: list[str]) -> str:
    return op.f(f"uq_evaluation_answers_{'_'.join(columns)}")


def upgrade() -> None:
    op.add_column("evaluation_dataset_rows", _json("expectations", "{}"))
    op.add_column("evaluation_runs", _json("checks", "[]"))
    op.add_column("evaluation_runs", _json("certainty", "[]"))
    op.add_column("evaluation_runs", sa.Column("repeats", sa.Integer(), server_default=sa.text("1"), nullable=False))
    with op.batch_alter_table("evaluation_answers") as batch:
        batch.add_column(_json("expectations", "{}"))
        batch.add_column(_json("documents", "[]"))
        batch.add_column(_json("checks", "[]"))
        batch.add_column(sa.Column("repeat", sa.Integer(), server_default=sa.text("1"), nullable=False))
        batch.drop_constraint(_unique(ONCE), type_="unique")
        batch.create_unique_constraint(_unique(AGAIN), AGAIN)


def downgrade() -> None:
    """Only the first answer to each question is kept. Evaluations of a search alone cannot be told in the old form
    and are deleted."""
    runs = sa.table("evaluation_runs", sa.column("id"), sa.column("variants", JSONColumn))
    conn = op.get_bind()
    for row in conn.execute(sa.select(runs)).all():
        if any(variant["kind"] == "knowledge" for variant in row.variants):
            conn.execute(sa.delete(runs).where(runs.c.id == row.id))
    op.execute(sa.text("DELETE FROM evaluation_answers WHERE repeat > 1"))
    with op.batch_alter_table("evaluation_answers") as batch:
        batch.drop_constraint(_unique(AGAIN), type_="unique")
        batch.create_unique_constraint(_unique(ONCE), ONCE)
        for name in ("repeat", "checks", "documents", "expectations"):
            batch.drop_column(name)
    with op.batch_alter_table("evaluation_runs") as batch:
        for name in ("repeats", "certainty", "checks"):
            batch.drop_column(name)
    op.drop_column("evaluation_dataset_rows", "expectations")
