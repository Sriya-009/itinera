"""Add webhook leases and stable per-refund request identifiers.

Revision ID: 0006_transaction_recovery
Revises: 0005_payment_reliability
"""
from alembic import op
import sqlalchemy as sa

revision = '0006_transaction_recovery'
down_revision = '0005_payment_reliability'
branch_labels = None
depends_on = None

def upgrade():
    op.add_column('payment_webhook_events', sa.Column('lease_expires_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('refunds', sa.Column('request_key', sa.String(100), nullable=True))
    op.execute("UPDATE refunds SET request_key = 'legacy_' || CAST(id AS VARCHAR(80)) WHERE request_key IS NULL")
    with op.batch_alter_table('refunds') as batch:
        batch.alter_column('request_key', existing_type=sa.String(100), nullable=False)
        batch.create_unique_constraint('uq_refunds_request_key', ['request_key'])

def downgrade():
    with op.batch_alter_table('refunds') as batch:
        batch.drop_constraint('uq_refunds_request_key', type_='unique')
        batch.drop_column('request_key')
    op.drop_column('payment_webhook_events', 'lease_expires_at')
