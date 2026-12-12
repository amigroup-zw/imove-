"""initial schema

Revision ID: 0001
Revises:
Create Date: 2026-12-12

The canonical table definitions live in `app/models.py` (document 04). This
first migration creates every table from that source of truth. Subsequent
migrations will be explicit, additive Alembic revisions.
"""

from alembic import op

import app.models  # noqa: F401  (register models)
from app.db import Base

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
