"""Add durable webhook processing state for retry/reconciliation.

Revision ID: 0005_payment_reliability
Revises: 0004_commerce
"""
from alembic import op
import sqlalchemy as sa

revision = '0005_payment_reliability'
down_revision = '0004_commerce'
branch_labels = None
depends_on = None

def upgrade():
    op.add_column('payment_webhook_events', sa.Column('status', sa.String(24), nullable=False, server_default='pending'))
    op.add_column('payment_webhook_events', sa.Column('attempts', sa.Integer(), nullable=False, server_default='0'))
    op.add_column('payment_webhook_events', sa.Column('last_error', sa.String(1000), nullable=False, server_default=''))
    op.add_column('payment_webhook_events', sa.Column('processed_at', sa.DateTime(timezone=True), nullable=True))
    op.create_index('ix_payment_webhook_events_status', 'payment_webhook_events', ['status'])
    op.execute("UPDATE payment_webhook_events SET status = CASE WHEN processed = 1 THEN 'processed' ELSE 'pending' END")

def downgrade():
    op.drop_index('ix_payment_webhook_events_status', table_name='payment_webhook_events')
    op.drop_column('payment_webhook_events', 'processed_at')
    op.drop_column('payment_webhook_events', 'last_error')
    op.drop_column('payment_webhook_events', 'attempts')
    op.drop_column('payment_webhook_events', 'status')
