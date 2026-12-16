"""Persist pending Duffel flight cancellation quotes for explicit customer approval."""
from alembic import op
import sqlalchemy as sa

revision = "0010_duffel_cancellation_quotes"
down_revision = "0009_trip_budget_allocations"
branch_labels = None
depends_on = None

def upgrade():
    op.add_column("flight_bookings", sa.Column("provider_cancellation_id", sa.String(length=180), nullable=True))
    op.add_column("flight_bookings", sa.Column("provider_cancellation_refund_amount", sa.String(length=40), nullable=True))
    op.add_column("flight_bookings", sa.Column("provider_cancellation_refund_currency", sa.String(length=8), nullable=True))
    op.add_column("flight_bookings", sa.Column("provider_cancellation_refund_to", sa.String(length=40), nullable=True))
    op.add_column("flight_bookings", sa.Column("provider_cancellation_expires_at", sa.String(length=80), nullable=True))

def downgrade():
    op.drop_column("flight_bookings", "provider_cancellation_expires_at")
    op.drop_column("flight_bookings", "provider_cancellation_refund_to")
    op.drop_column("flight_bookings", "provider_cancellation_refund_currency")
    op.drop_column("flight_bookings", "provider_cancellation_refund_amount")
    op.drop_column("flight_bookings", "provider_cancellation_id")
