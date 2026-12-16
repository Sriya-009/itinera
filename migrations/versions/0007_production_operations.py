"""Production operations: webhook fencing and durable operational jobs.

Revision ID: 0007_production_operations
Revises: 0006_transaction_recovery
"""
from alembic import op
import sqlalchemy as sa

revision = '0007_production_operations'
down_revision = '0006_transaction_recovery'
branch_labels = None
depends_on = None

def upgrade():
    op.add_column('payment_webhook_events', sa.Column('lease_token', sa.String(64), nullable=False, server_default=''))
    op.create_table(
        'operational_jobs',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('job_type', sa.String(80), nullable=False),
        sa.Column('payload_json', sa.Text(), nullable=False, server_default='{}'),
        sa.Column('status', sa.String(24), nullable=False, server_default='pending'),
        sa.Column('attempts', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('available_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('locked_until', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_error', sa.String(1000), nullable=False, server_default=''),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index('ix_operational_jobs_job_type', 'operational_jobs', ['job_type'])
    op.create_index('ix_operational_jobs_status', 'operational_jobs', ['status'])
    op.create_index('ix_operational_jobs_available_at', 'operational_jobs', ['available_at'])

def downgrade():
    op.drop_index('ix_operational_jobs_available_at', table_name='operational_jobs')
    op.drop_index('ix_operational_jobs_status', table_name='operational_jobs')
    op.drop_index('ix_operational_jobs_job_type', table_name='operational_jobs')
    op.drop_table('operational_jobs')
    op.drop_column('payment_webhook_events', 'lease_token')
