"""Order of the target muscles, gentler candidates (BR11)

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-29
"""
from pathlib import Path

from alembic import context, op

revision = "0010"
down_revision = "0009"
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
    _run_sql_file("11_target_order.sql")


def downgrade() -> None:
    _run_sql_file("11_target_order_down.sql")
