"""Add travel preference profile fields and CRM enquiry pipeline."""
from alembic import op
import sqlalchemy as sa

revision = '0012_conversational_planning_crm'
down_revision = '0011_encrypted_provider_booking_details'
branch_labels = None
depends_on = None

def upgrade():
    op.add_column('user_preferences', sa.Column('preferred_destinations', sa.Text(), nullable=False, server_default='[]'))
    op.add_column('user_preferences', sa.Column('hotel_category', sa.String(length=40), nullable=False, server_default='Any'))
    op.add_column('user_preferences', sa.Column('food_preferences', sa.Text(), nullable=False, server_default='[]'))
    op.add_column('user_preferences', sa.Column('departure_airport', sa.String(length=3), nullable=False, server_default=''))
    op.add_column('user_preferences', sa.Column('travel_group', sa.String(length=20), nullable=False, server_default='Any'))
    op.add_column('user_preferences', sa.Column('typical_budget_inr', sa.Integer(), nullable=False, server_default='0'))
    op.create_table('travel_enquiries',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('assigned_admin', sa.String(255), nullable=True),
        sa.Column('title', sa.String(180), nullable=False, server_default='Travel enquiry'),
        sa.Column('destination', sa.String(180), nullable=False, server_default=''),
        sa.Column('departure_city', sa.String(120), nullable=False, server_default=''),
        sa.Column('start_date', sa.String(10), nullable=False, server_default=''),
        sa.Column('end_date', sa.String(10), nullable=False, server_default=''),
        sa.Column('travellers', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('budget_inr', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('interests', sa.Text(), nullable=False, server_default='[]'),
        sa.Column('package_interest', sa.String(30), nullable=False, server_default=''),
        sa.Column('status', sa.String(24), nullable=False, server_default='new'),
        sa.Column('follow_up_at', sa.String(32), nullable=True),
        sa.Column('notes', sa.Text(), nullable=False, server_default=''),
        sa.Column('conversation_id', sa.String(80), nullable=False, server_default='default'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index('ix_travel_enquiries_user_id', 'travel_enquiries', ['user_id'])
    op.create_index('ix_travel_enquiries_status', 'travel_enquiries', ['status'])

def downgrade():
    op.drop_index('ix_travel_enquiries_status', table_name='travel_enquiries')
    op.drop_index('ix_travel_enquiries_user_id', table_name='travel_enquiries')
    op.drop_table('travel_enquiries')
    for column in ('typical_budget_inr','travel_group','departure_airport','food_preferences','hotel_category','preferred_destinations'):
        op.drop_column('user_preferences', column)
