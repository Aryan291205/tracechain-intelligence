"""Initial TRACECHAIN INTELLIGENCE schema baseline.

Revision ID: 0001_initial_schema
Revises: None
Create Date: 2026-12-28
"""
from typing import Sequence, Union

from alembic import op

from app.core.database import Base
from app.models import entities  # noqa: F401 — ensure all tables are registered

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind, checkfirst=True)
