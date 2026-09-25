"""Create one-time Robokassa subscription invoice records.

Revision ID: 0127
Revises: 0126
"""

import sqlalchemy as sa
from alembic import op


revision = '0127'
down_revision = '0126'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'robokassa_payments',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
        sa.Column(
            'subscription_id',
            sa.Integer(),
            sa.ForeignKey('subscriptions.id', ondelete='RESTRICT'),
            nullable=False,
        ),
        sa.Column('amount_kopeks', sa.Integer(), nullable=False),
        sa.Column('order_snapshot', sa.JSON(), nullable=False),
        sa.Column('payment_url', sa.Text(), nullable=True),
        sa.Column('status', sa.String(24), nullable=False, server_default='pending'),
        sa.Column('transaction_id', sa.Integer(), sa.ForeignKey('transactions.id'), nullable=True),
        sa.Column('callback_payload', sa.JSON(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('paid_at', sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint('amount_kopeks > 0', name='ck_robokassa_amount_positive'),
        sa.UniqueConstraint('transaction_id', name='uq_robokassa_transaction_id'),
    )
    op.create_index('ix_robokassa_payments_user_id', 'robokassa_payments', ['user_id'])
    op.create_index('ix_robokassa_payments_subscription_id', 'robokassa_payments', ['subscription_id'])


def downgrade() -> None:
    op.drop_table('robokassa_payments')
