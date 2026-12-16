"""Separate admin sessions and persisted travel search history.

Revision ID: 0008_admin_dashboard
Revises: 0007_production_operations
"""
from alembic import op
import sqlalchemy as sa

revision = '0008_admin_dashboard'
down_revision = '0007_production_operations'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'admin_sessions',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('token_id', sa.String(64), nullable=False),
        sa.Column('email', sa.String(255), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index('ix_admin_sessions_token_id', 'admin_sessions', ['token_id'], unique=True)
    op.create_index('ix_admin_sessions_expires_at', 'admin_sessions', ['expires_at'])

    op.create_table(
        'flight_search_history',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('idempotency_key', sa.String(100), nullable=True),
        sa.Column('origin', sa.String(3), nullable=False),
        sa.Column('destination', sa.String(3), nullable=False),
        sa.Column('departure_date', sa.String(10), nullable=False),
        sa.Column('return_date', sa.String(10), nullable=True),
        sa.Column('adults', sa.Integer(), nullable=False),
        sa.Column('provider', sa.String(40), nullable=False, server_default='SerpApi / Google Flights'),
        sa.Column('results_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('results_json', sa.Text(), nullable=False, server_default='[]'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint('user_id', 'idempotency_key', name='uq_flight_search_user_idempotency'),
    )
    op.create_index('ix_flight_search_history_user_id', 'flight_search_history', ['user_id'])
    op.create_index('ix_flight_search_user_created', 'flight_search_history', ['user_id', 'created_at'])
    op.create_index('ix_flight_search_route', 'flight_search_history', ['origin', 'destination'])

    op.create_table(
        'hotel_search_history',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('idempotency_key', sa.String(100), nullable=True),
        sa.Column('city', sa.String(100), nullable=False),
        sa.Column('check_in', sa.String(10), nullable=False),
        sa.Column('check_out', sa.String(10), nullable=False),
        sa.Column('adults', sa.Integer(), nullable=False),
        sa.Column('provider', sa.String(40), nullable=False, server_default='FX-Port'),
        sa.Column('results_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('results_json', sa.Text(), nullable=False, server_default='[]'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint('user_id', 'idempotency_key', name='uq_hotel_search_user_idempotency'),
    )
    op.create_index('ix_hotel_search_history_user_id', 'hotel_search_history', ['user_id'])
    op.create_index('ix_hotel_search_user_created', 'hotel_search_history', ['user_id', 'created_at'])
    op.create_index('ix_hotel_search_city_created', 'hotel_search_history', ['city', 'created_at'])


def downgrade():
    op.drop_index('ix_hotel_search_city_created', table_name='hotel_search_history')
    op.drop_index('ix_hotel_search_user_created', table_name='hotel_search_history')
    op.drop_index('ix_hotel_search_history_user_id', table_name='hotel_search_history')
    op.drop_table('hotel_search_history')
    op.drop_index('ix_flight_search_route', table_name='flight_search_history')
    op.drop_index('ix_flight_search_user_created', table_name='flight_search_history')
    op.drop_index('ix_flight_search_history_user_id', table_name='flight_search_history')
    op.drop_table('flight_search_history')
    op.drop_index('ix_admin_sessions_expires_at', table_name='admin_sessions')
    op.drop_index('ix_admin_sessions_token_id', table_name='admin_sessions')
    op.drop_table('admin_sessions')
