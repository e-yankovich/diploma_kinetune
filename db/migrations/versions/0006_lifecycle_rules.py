"""Life cycle rules: plan lock after the closed check-in, session edit and delete, undo of decisions, password change time

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-15
"""
from pathlib import Path

from alembic import context, op

revision = "0006"
down_revision = "0005"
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
    _run_sql_file("07_lifecycle_rules.sql")


def downgrade() -> None:
    _run_sql_file("07_lifecycle_rules_down.sql")
