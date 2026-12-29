"""Static share: at most 65 % of the main part (BR5)

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-29
"""
from pathlib import Path

from alembic import context, op

revision = "0009"
down_revision = "0008"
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
    _run_sql_file("10_static_share.sql")


def downgrade() -> None:
    _run_sql_file("10_static_share_down.sql")
