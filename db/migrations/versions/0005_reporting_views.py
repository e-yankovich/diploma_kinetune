"""Reporting views: check-in summary, KPIs per session and per coach, masked accounts

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-04
"""
from pathlib import Path

from alembic import context, op

revision = "0005"
down_revision = "0004"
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
    _run_sql_file("06_reporting_views.sql")


def downgrade() -> None:
    # dependent views first
    op.execute("DROP VIEW kinetune.v_coach_kpi")
    op.execute("DROP VIEW kinetune.v_session_kpi")
    op.execute("DROP VIEW kinetune.v_checkin_discomfort")
    op.execute("DROP VIEW kinetune.v_checkin_summary")
    op.execute("DROP VIEW kinetune.v_app_user_masked")
    op.execute("DROP FUNCTION kinetune.mask_email(text)")
