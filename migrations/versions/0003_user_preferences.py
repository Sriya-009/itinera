"""Add persistent per-user travel preferences.

Revision ID: 0003_user_preferences
Revises: 0002_chat_conversations
"""
from alembic import op
import sqlalchemy as sa

revision = '0003_user_preferences'
down_revision = '0002_chat_conversations'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'user_preferences',
        sa.Column('id', sa.Integer(), primary_key=True, nullable=False),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('pace', sa.String(length=20), nullable=False, server_default='Balanced'),
        sa.Column('currency', sa.String(length=8), nullable=False, server_default='INR'),
        sa.Column('interests', sa.Text(), nullable=False, server_default='[]'),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index('ix_user_preferences_user_id', 'user_preferences', ['user_id'], unique=True)


def downgrade():
    op.drop_index('ix_user_preferences_user_id', table_name='user_preferences')
    op.drop_table('user_preferences')
