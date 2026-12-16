"""Add user-scoped conversation identifiers to chat messages.

Revision ID: 0002_chat_conversations
Revises: 0001_initial
"""
from alembic import op
import sqlalchemy as sa

revision = '0002_chat_conversations'
down_revision = '0001_initial'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('chat_messages', sa.Column('conversation_id', sa.String(length=80), nullable=False, server_default='default'))
    op.create_index('ix_chat_messages_conversation_id', 'chat_messages', ['conversation_id'])


def downgrade():
    op.drop_index('ix_chat_messages_conversation_id', table_name='chat_messages')
    op.drop_column('chat_messages', 'conversation_id')
