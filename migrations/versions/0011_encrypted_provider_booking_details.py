"""Store provider confirmation and ticket details encrypted at rest."""
from alembic import op
import sqlalchemy as sa

revision = "0011_encrypted_provider_booking_details"
down_revision = "0010_duffel_cancellation_quotes"
branch_labels = None
depends_on = None

def upgrade():
    op.add_column("flight_bookings", sa.Column("provider_details_encrypted", sa.Text(), nullable=True))
    op.add_column("hotel_bookings", sa.Column("provider_details_encrypted", sa.Text(), nullable=True))

def downgrade():
    op.drop_column("hotel_bookings", "provider_details_encrypted")
    op.drop_column("flight_bookings", "provider_details_encrypted")
