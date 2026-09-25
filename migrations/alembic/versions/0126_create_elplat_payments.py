"""Create one-off dynamic SBP QR orders for НКО ЭЛПЛАТ.

Revision ID: 0126
Revises: 0125
"""

import sqlalchemy as sa
from alembic import op


revision = '0126'
down_revision = '0125'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'elplat_payments',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('order_id', sa.String(64), nullable=False),
        sa.Column('qrc_id', sa.String(64), nullable=True),
        sa.Column('amount_kopeks', sa.Integer(), nullable=False),
        sa.Column('qr_data', sa.Text(), nullable=True),
        sa.Column('status', sa.String(24), nullable=False, server_default='pending'),
        sa.Column('ebl27', sa.String(64), nullable=True),
        sa.Column('transaction_id', sa.Integer(), sa.ForeignKey('transactions.id'), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('paid_at', sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint('amount_kopeks > 0', name='ck_elplat_amount_positive'),
        sa.UniqueConstraint('order_id', name='uq_elplat_order_id'),
        sa.UniqueConstraint('qrc_id', name='uq_elplat_qrc_id'),
        sa.UniqueConstraint('ebl27', name='uq_elplat_ebl27'),
        sa.UniqueConstraint('transaction_id', name='uq_elplat_transaction_id'),
    )
    op.create_index('ix_elplat_payments_user_id', 'elplat_payments', ['user_id'])


def downgrade() -> None:
    op.drop_table('elplat_payments')
