"""lunar calendar support for events

Revision ID: 015
Revises: 014
Create Date: 2026-12-22

Adds is_lunar and is_leap_month flags to events so dates can be tracked on the
Chinese lunar calendar (with optional leap month) alongside Gregorian dates.
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "015"
down_revision: Union[str, None] = "014"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("events", sa.Column("is_lunar", sa.Boolean(), nullable=False, server_default="0"))
    op.add_column("events", sa.Column("is_leap_month", sa.Boolean(), nullable=False, server_default="0"))


def downgrade() -> None:
    with op.batch_alter_table("events") as batch:
        batch.drop_column("is_leap_month")
        batch.drop_column("is_lunar")
