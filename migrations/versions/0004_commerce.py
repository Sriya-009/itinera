"""Add booking, payment, refund, webhook, status-history and notification tables.

Revision ID: 0004_commerce
Revises: 0003_user_preferences
"""
from alembic import op
import sqlalchemy as sa
revision = '0004_commerce'
down_revision = '0003_user_preferences'
branch_labels = None
depends_on = None

def upgrade():
    op.create_table('flight_bookings',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('trip_id', sa.Integer(), sa.ForeignKey('trips.id', ondelete='SET NULL')),
        sa.Column('provider', sa.String(40), nullable=False, server_default='Amadeus'),
        sa.Column('provider_order_id', sa.String(180), nullable=False, server_default=''),
        sa.Column('provider_reference', sa.String(180), nullable=False, server_default=''),
        sa.Column('status', sa.String(40), nullable=False, server_default='payment_pending'),
        sa.Column('amount_minor', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('currency', sa.String(8), nullable=False, server_default='INR'),
        sa.Column('offer_json', sa.Text(), nullable=False, server_default='{}'),
        sa.Column('travelers_json', sa.Text(), nullable=False, server_default='[]'),
        sa.Column('idempotency_key', sa.String(100), nullable=False, unique=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))
    for col in ('user_id','trip_id','status','idempotency_key'):
        op.create_index(f'ix_flight_bookings_{col}', 'flight_bookings', [col], unique=(col=='idempotency_key'))
    op.create_table('hotel_bookings',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('trip_id', sa.Integer(), sa.ForeignKey('trips.id', ondelete='SET NULL')),
        sa.Column('provider', sa.String(40), nullable=False, server_default='Amadeus'),
        sa.Column('provider_order_id', sa.String(180), nullable=False, server_default=''),
        sa.Column('provider_reference', sa.String(180), nullable=False, server_default=''),
        sa.Column('status', sa.String(40), nullable=False, server_default='payment_pending'),
        sa.Column('amount_minor', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('currency', sa.String(8), nullable=False, server_default='INR'),
        sa.Column('offer_json', sa.Text(), nullable=False, server_default='{}'),
        sa.Column('guests_json', sa.Text(), nullable=False, server_default='[]'),
        sa.Column('hotel_details_json', sa.Text(), nullable=False, server_default='{}'),
        sa.Column('idempotency_key', sa.String(100), nullable=False, unique=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))
    for col in ('user_id','trip_id','status','idempotency_key'):
        op.create_index(f'ix_hotel_bookings_{col}', 'hotel_bookings', [col], unique=(col=='idempotency_key'))
    op.create_table('passengers', sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('flight_booking_id',sa.Integer(),sa.ForeignKey('flight_bookings.id',ondelete='CASCADE'),nullable=False),
        sa.Column('first_name',sa.String(512),nullable=False),sa.Column('last_name',sa.String(512),nullable=False),
        sa.Column('date_of_birth',sa.String(128),nullable=False),sa.Column('gender',sa.String(128),nullable=False),
        sa.Column('email',sa.String(1024),nullable=False),sa.Column('phone',sa.String(512),nullable=False))
    op.create_index('ix_passengers_flight_booking_id','passengers',['flight_booking_id'])
    op.create_table('payments',sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('user_id',sa.Integer(),sa.ForeignKey('users.id',ondelete='CASCADE'),nullable=False),
        sa.Column('flight_booking_id',sa.Integer(),sa.ForeignKey('flight_bookings.id',ondelete='SET NULL')),
        sa.Column('hotel_booking_id',sa.Integer(),sa.ForeignKey('hotel_bookings.id',ondelete='SET NULL')),
        sa.Column('gateway',sa.String(30),nullable=False,server_default='razorpay'),
        sa.Column('gateway_order_id',sa.String(180),nullable=False,unique=True),
        sa.Column('gateway_payment_id',sa.String(180),nullable=False,server_default=''),
        sa.Column('status',sa.String(30),nullable=False,server_default='created'),
        sa.Column('amount_minor',sa.Integer(),nullable=False),sa.Column('currency',sa.String(8),nullable=False,server_default='INR'),
        sa.Column('receipt',sa.String(100),nullable=False,unique=True),
        sa.Column('created_at',sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()),
        sa.Column('updated_at',sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()))
    for col in ('user_id','flight_booking_id','hotel_booking_id','gateway_payment_id','status'):
        op.create_index(f'ix_payments_{col}','payments',[col])
    op.create_table('refunds',sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('payment_id',sa.Integer(),sa.ForeignKey('payments.id',ondelete='CASCADE'),nullable=False),
        sa.Column('gateway_refund_id',sa.String(180),nullable=True,unique=True),
        sa.Column('status',sa.String(30),nullable=False,server_default='pending'),sa.Column('amount_minor',sa.Integer(),nullable=False),
        sa.Column('reason',sa.String(500),nullable=False,server_default=''),sa.Column('idempotency_key',sa.String(100),nullable=False,unique=True),
        sa.Column('created_at',sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()))
    op.create_index('ix_refunds_payment_id','refunds',['payment_id']); op.create_index('ix_refunds_status','refunds',['status'])
    op.create_table('booking_status_history',sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('booking_kind',sa.String(20),nullable=False),sa.Column('booking_id',sa.Integer(),nullable=False),
        sa.Column('user_id',sa.Integer(),sa.ForeignKey('users.id',ondelete='CASCADE'),nullable=False),
        sa.Column('old_status',sa.String(40),nullable=False,server_default=''),sa.Column('new_status',sa.String(40),nullable=False),
        sa.Column('note',sa.String(500),nullable=False,server_default=''),sa.Column('created_at',sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()))
    for col in ('booking_kind','booking_id','user_id'): op.create_index(f'ix_booking_status_history_{col}','booking_status_history',[col])
    op.create_table('payment_webhook_events',sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('gateway_event_id',sa.String(180),nullable=False,unique=True),sa.Column('event_type',sa.String(100),nullable=False),
        sa.Column('payload_hash',sa.String(64),nullable=False),sa.Column('processed',sa.Boolean(),nullable=False,server_default=sa.false()),
        sa.Column('received_at',sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()))
    op.create_table('notifications',sa.Column('id',sa.Integer(),primary_key=True),
        sa.Column('user_id',sa.Integer(),sa.ForeignKey('users.id',ondelete='CASCADE'),nullable=False),
        sa.Column('category',sa.String(40),nullable=False,server_default='booking'),sa.Column('title',sa.String(180),nullable=False),
        sa.Column('message',sa.String(1000),nullable=False),sa.Column('read_at',sa.DateTime(timezone=True)),
        sa.Column('created_at',sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()))
    op.create_index('ix_notifications_user_id','notifications',['user_id'])

def downgrade():
    op.drop_index('ix_notifications_user_id',table_name='notifications'); op.drop_table('notifications')
    op.drop_table('payment_webhook_events')
    for col in ('booking_kind','booking_id','user_id'): op.drop_index(f'ix_booking_status_history_{col}',table_name='booking_status_history')
    op.drop_table('booking_status_history')
    op.drop_index('ix_refunds_status',table_name='refunds'); op.drop_index('ix_refunds_payment_id',table_name='refunds'); op.drop_table('refunds')
    for col in ('user_id','flight_booking_id','hotel_booking_id','gateway_payment_id','status'): op.drop_index(f'ix_payments_{col}',table_name='payments')
    op.drop_table('payments'); op.drop_index('ix_passengers_flight_booking_id',table_name='passengers'); op.drop_table('passengers')
    for col in ('user_id','trip_id','status','idempotency_key'): op.drop_index(f'ix_hotel_bookings_{col}',table_name='hotel_bookings')
    op.drop_table('hotel_bookings')
    for col in ('user_id','trip_id','status','idempotency_key'): op.drop_index(f'ix_flight_bookings_{col}',table_name='flight_bookings')
    op.drop_table('flight_bookings')
