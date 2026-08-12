"""add scrip_code to bse_sector_cache

Revision ID: 219f943b2334
Revises: 1a409caae1e8
Create Date: 2026-08-12 08:21:29.122188

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '219f943b2334'
down_revision: Union[str, None] = '1a409caae1e8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # SQLite has no native ALTER COLUMN -- batch mode recreates the table
    # under the hood, which autogenerate's plain op.alter_column() doesn't
    # do on its own (only Postgres/MySQL support that directly).
    with op.batch_alter_table('bse_sector_cache') as batch_op:
        batch_op.add_column(sa.Column('scrip_code', sa.String(), nullable=True))
        batch_op.alter_column('sector', existing_type=sa.VARCHAR(), nullable=True)


def downgrade() -> None:
    with op.batch_alter_table('bse_sector_cache') as batch_op:
        batch_op.alter_column('sector', existing_type=sa.VARCHAR(), nullable=False)
        batch_op.drop_column('scrip_code')
