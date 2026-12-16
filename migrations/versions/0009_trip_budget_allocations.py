"""Add category-level INR budget allocations to trips.

Revision ID: 0009_trip_budget_allocations
Revises: 0008_admin_dashboard
"""
from alembic import op
import sqlalchemy as sa

revision = '0009_trip_budget_allocations'
down_revision = '0008_admin_dashboard'
branch_labels = None
depends_on = None

def upgrade():
    op.add_column('trips', sa.Column('flight_budget_inr', sa.Integer(), nullable=False, server_default='0'))
    op.add_column('trips', sa.Column('hotel_budget_inr', sa.Integer(), nullable=False, server_default='0'))
    op.add_column('trips', sa.Column('food_budget_inr', sa.Integer(), nullable=False, server_default='0'))

def downgrade():
    op.drop_column('trips', 'food_budget_inr')
    op.drop_column('trips', 'hotel_budget_inr')
    op.drop_column('trips', 'flight_budget_inr')
