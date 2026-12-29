"""Alternating sides: total repetitions, even number, no doubled duration

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-28
"""
from pathlib import Path

from alembic import context, op

revision = "0008"
down_revision = "0007"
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
    _run_sql_file("09_alternating_sides.sql")


def downgrade() -> None:
    _run_sql_file("09_alternating_sides_down.sql")
