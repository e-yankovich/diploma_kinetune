"""Two sets of recommendations, Rules and AI, and the log of the agent

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-30
"""
from pathlib import Path

from alembic import context, op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None

SQL_DIR = Path(__file__).resolve().parents[2]  # db/


def _run_sql_file(name: str) -> None:
    sql = (SQL_DIR / name).read_text(encoding="utf-8")
    if context.is_offline_mode():
        op.execute(sql)
        return
    # whole script in one call (simple query protocol), same transaction as Alembic
    op.get_bind().connection.driver_connection.execute_simple(sql)


def upgrade() -> None:
    _run_sql_file("12_recommendation_sets.sql")


def downgrade() -> None:
    _run_sql_file("12_recommendation_sets_down.sql")
