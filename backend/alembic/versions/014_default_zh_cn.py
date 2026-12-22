"""default user language zh-CN

Revision ID: 014
Revises: 013
Create Date: 2026-12-22

Updates the default value of users.language to zh-CN for new accounts while
keeping existing users' saved language preferences untouched.
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "014"
down_revision: Union[str, None] = "013"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.alter_column("language", existing_type=sa.String(10), nullable=False, server_default="zh-CN")


def downgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.alter_column("language", existing_type=sa.String(10), nullable=False, server_default="en")
