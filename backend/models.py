from sqlalchemy import String, Integer, Text, ForeignKey, DateTime, func, Float, Boolean, Index, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .database import Base

class User(Base):
    __tablename__ = 'users'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[str] = mapped_column(DateTime(timezone=True), server_default=func.now())
    trips = relationship('Trip', back_populates='owner', cascade='all, delete-orphan')
    chats = relationship('ChatMessage', back_populates='owner', cascade='all, delete-orphan')

class Trip(Base):
    __tablename__ = 'trips'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), index=True)
    title: Mapped[str] = mapped_column(String(180))
    destination: Mapped[str] = mapped_column(String(180))
    start_date: Mapped[str] = mapped_column(String(20), default='')
    end_date: Mapped[str] = mapped_column(String(20), default='')
    budget: Mapped[int] = mapped_column(Integer, default=0)
    flight_budget_inr: Mapped[int] = mapped_column(Integer, default=0)
    hotel_budget_inr: Mapped[int] = mapped_column(Integer, default=0)
    food_budget_inr: Mapped[int] = mapped_column(Integer, default=0)
    itinerary: Mapped[str] = mapped_column(Text, default='[]')
    created_at: Mapped[str] = mapped_column(DateTime(timezone=True), server_default=func.now())
    owner = relationship('User', back_populates='trips')

class ChatMessage(Base):
    __tablename__ = 'chat_messages'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), index=True)
    role: Mapped[str] = mapped_column(String(20))
    content: Mapped[str] = mapped_column(Text)
    conversation_id: Mapped[str] = mapped_column(String(80), nullable=False, default='default', index=True)
    created_at: Mapped[str] = mapped_column(DateTime(timezone=True), server_default=func.now())
    owner = relationship('User', back_populates='chats')

class AdminSession(Base):
    __tablename__ = 'admin_sessions'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    token_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    email: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[str] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[str] = mapped_column(DateTime(timezone=True), index=True)
    revoked_at: Mapped[str | None] = mapped_column(DateTime(timezone=True), nullable=True)

class FlightSearchHistory(Base):
    __tablename__ = 'flight_search_history'
    __table_args__ = (
        UniqueConstraint('user_id', 'idempotency_key', name='uq_flight_search_user_idempotency'),
        Index('ix_flight_search_user_created', 'user_id', 'created_at'),
        Index('ix_flight_search_route', 'origin', 'destination'),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), index=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(100), nullable=True)
    origin: Mapped[str] = mapped_column(String(3))
    destination: Mapped[str] = mapped_column(String(3))
    departure_date: Mapped[str] = mapped_column(String(10))
    return_date: Mapped[str | None] = mapped_column(String(10), nullable=True)
    adults: Mapped[int] = mapped_column(Integer)
    provider: Mapped[str] = mapped_column(String(40), default='SerpApi / Google Flights')
    results_count: Mapped[int] = mapped_column(Integer, default=0)
    results_json: Mapped[str] = mapped_column(Text, default='[]')
    created_at: Mapped[str] = mapped_column(DateTime(timezone=True), server_default=func.now())

class HotelSearchHistory(Base):
    __tablename__ = 'hotel_search_history'
    __table_args__ = (
        UniqueConstraint('user_id', 'idempotency_key', name='uq_hotel_search_user_idempotency'),
        Index('ix_hotel_search_user_created', 'user_id', 'created_at'),
        Index('ix_hotel_search_city_created', 'city', 'created_at'),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), index=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(100), nullable=True)
    city: Mapped[str] = mapped_column(String(100))
    check_in: Mapped[str] = mapped_column(String(10))
    check_out: Mapped[str] = mapped_column(String(10))
    adults: Mapped[int] = mapped_column(Integer)
    provider: Mapped[str] = mapped_column(String(40), default='FX-Port')
    results_count: Mapped[int] = mapped_column(Integer, default=0)
    results_json: Mapped[str] = mapped_column(Text, default='[]')
    created_at: Mapped[str] = mapped_column(DateTime(timezone=True), server_default=func.now())

class BookingRecord(Base):
    """Local booking lifecycle record; it is not proof of a provider reservation."""
    __tablename__ = 'booking_records'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), index=True)
    trip_id: Mapped[int | None] = mapped_column(ForeignKey('trips.id', ondelete='SET NULL'), nullable=True)
    kind: Mapped[str] = mapped_column(String(20))
    provider: Mapped[str] = mapped_column(String(40), default='')
    provider_reference: Mapped[str] = mapped_column(String(180), default='')
    status: Mapped[str] = mapped_column(String(30), default='draft')
    amount: Mapped[float] = mapped_column(Float, default=0)
    currency: Mapped[str] = mapped_column(String(8), default='INR')
    notes: Mapped[str] = mapped_column(Text, default='')
    created_at: Mapped[str] = mapped_column(DateTime(timezone=True), server_default=func.now())


class UserPreference(Base):
    __tablename__ = 'user_preferences'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), unique=True, index=True)
    pace: Mapped[str] = mapped_column(String(20), default='Balanced')
    currency: Mapped[str] = mapped_column(String(8), default='INR')
    interests: Mapped[str] = mapped_column(Text, default='[]')
    preferred_destinations: Mapped[str] = mapped_column(Text, default='[]')
    hotel_category: Mapped[str] = mapped_column(String(40), default='Any')
    food_preferences: Mapped[str] = mapped_column(Text, default='[]')
    departure_airport: Mapped[str] = mapped_column(String(3), default='')
    travel_group: Mapped[str] = mapped_column(String(20), default='Any')
    typical_budget_inr: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[str] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    owner = relationship('User')




class SavedTravelPackage(Base):
    __tablename__ = 'saved_travel_packages'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), index=True)
    destination: Mapped[str] = mapped_column(String(180), default='')
    package_tier: Mapped[str] = mapped_column(String(30), default='')
    package_json: Mapped[str] = mapped_column(Text, default='{}')
    created_at: Mapped[str] = mapped_column(DateTime(timezone=True), server_default=func.now())

class TravelEnquiry(Base):
    __tablename__ = 'travel_enquiries'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), index=True)
    assigned_admin: Mapped[str | None] = mapped_column(String(255), nullable=True)
    title: Mapped[str] = mapped_column(String(180), default='Travel enquiry')
    destination: Mapped[str] = mapped_column(String(180), default='')
    departure_city: Mapped[str] = mapped_column(String(120), default='')
    start_date: Mapped[str] = mapped_column(String(10), default='')
    end_date: Mapped[str] = mapped_column(String(10), default='')
    travellers: Mapped[int] = mapped_column(Integer, default=1)
    budget_inr: Mapped[int] = mapped_column(Integer, default=0)
    interests: Mapped[str] = mapped_column(Text, default='[]')
    package_interest: Mapped[str] = mapped_column(String(30), default='')
    status: Mapped[str] = mapped_column(String(24), default='new', index=True)
    follow_up_at: Mapped[str | None] = mapped_column(String(32), nullable=True)
    notes: Mapped[str] = mapped_column(Text, default='')
    conversation_id: Mapped[str] = mapped_column(String(80), default='default')
    created_at: Mapped[str] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[str] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

# Milestone 3.2 + 4 commerce and notification models.
class FlightBooking(Base):
    __tablename__ = 'flight_bookings'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), index=True)
    trip_id: Mapped[int | None] = mapped_column(ForeignKey('trips.id', ondelete='SET NULL'), nullable=True, index=True)
    provider: Mapped[str] = mapped_column(String(40), default='Provider pending')
    provider_order_id: Mapped[str] = mapped_column(String(180), default='')
    provider_reference: Mapped[str] = mapped_column(String(180), default='')
    provider_cancellation_id: Mapped[str | None] = mapped_column(String(180), nullable=True)
    provider_cancellation_refund_amount: Mapped[str | None] = mapped_column(String(40), nullable=True)
    provider_cancellation_refund_currency: Mapped[str | None] = mapped_column(String(8), nullable=True)
    provider_cancellation_refund_to: Mapped[str | None] = mapped_column(String(40), nullable=True)
    provider_cancellation_expires_at: Mapped[str | None] = mapped_column(String(80), nullable=True)
    status: Mapped[str] = mapped_column(String(40), default='payment_pending', index=True)
    amount_minor: Mapped[int] = mapped_column(Integer, default=0)
    currency: Mapped[str] = mapped_column(String(8), default='INR')
    offer_json: Mapped[str] = mapped_column(Text, default='{}')
    travelers_json: Mapped[str] = mapped_column(Text, default='[]')
    provider_details_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    created_at: Mapped[str] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[str] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

class HotelBooking(Base):
    __tablename__ = 'hotel_bookings'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), index=True)
    trip_id: Mapped[int | None] = mapped_column(ForeignKey('trips.id', ondelete='SET NULL'), nullable=True, index=True)
    provider: Mapped[str] = mapped_column(String(40), default='Provider pending')
    provider_order_id: Mapped[str] = mapped_column(String(180), default='')
    provider_reference: Mapped[str] = mapped_column(String(180), default='')
    status: Mapped[str] = mapped_column(String(40), default='payment_pending', index=True)
    amount_minor: Mapped[int] = mapped_column(Integer, default=0)
    currency: Mapped[str] = mapped_column(String(8), default='INR')
    offer_json: Mapped[str] = mapped_column(Text, default='{}')
    guests_json: Mapped[str] = mapped_column(Text, default='[]')
    hotel_details_json: Mapped[str] = mapped_column(Text, default='{}')
    provider_details_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    created_at: Mapped[str] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[str] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

class Passenger(Base):
    __tablename__ = 'passengers'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    flight_booking_id: Mapped[int] = mapped_column(ForeignKey('flight_bookings.id', ondelete='CASCADE'), index=True)
    first_name: Mapped[str] = mapped_column(String(512))
    last_name: Mapped[str] = mapped_column(String(512))
    date_of_birth: Mapped[str] = mapped_column(String(128))
    gender: Mapped[str] = mapped_column(String(128))
    email: Mapped[str] = mapped_column(String(1024))
    phone: Mapped[str] = mapped_column(String(512))

class Payment(Base):
    __tablename__ = 'payments'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), index=True)
    flight_booking_id: Mapped[int | None] = mapped_column(ForeignKey('flight_bookings.id', ondelete='SET NULL'), nullable=True, index=True)
    hotel_booking_id: Mapped[int | None] = mapped_column(ForeignKey('hotel_bookings.id', ondelete='SET NULL'), nullable=True, index=True)
    gateway: Mapped[str] = mapped_column(String(30), default='razorpay')
    gateway_order_id: Mapped[str] = mapped_column(String(180), unique=True, nullable=False)
    gateway_payment_id: Mapped[str] = mapped_column(String(180), default='', index=True)
    status: Mapped[str] = mapped_column(String(30), default='created', index=True)
    amount_minor: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(8), default='INR')
    receipt: Mapped[str] = mapped_column(String(100), unique=True)
    created_at: Mapped[str] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[str] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

class Refund(Base):
    __tablename__ = 'refunds'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    payment_id: Mapped[int] = mapped_column(ForeignKey('payments.id', ondelete='CASCADE'), index=True)
    gateway_refund_id: Mapped[str | None] = mapped_column(String(180), nullable=True, unique=True)
    status: Mapped[str] = mapped_column(String(30), default='pending', index=True)
    amount_minor: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(500), default='')
    idempotency_key: Mapped[str] = mapped_column(String(100), unique=True)
    request_key: Mapped[str] = mapped_column(String(100), nullable=False, unique=True, default='')
    created_at: Mapped[str] = mapped_column(DateTime(timezone=True), server_default=func.now())

class BookingStatusHistory(Base):
    __tablename__ = 'booking_status_history'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    booking_kind: Mapped[str] = mapped_column(String(20), index=True)
    booking_id: Mapped[int] = mapped_column(Integer, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), index=True)
    old_status: Mapped[str] = mapped_column(String(40), default='')
    new_status: Mapped[str] = mapped_column(String(40))
    note: Mapped[str] = mapped_column(String(500), default='')
    created_at: Mapped[str] = mapped_column(DateTime(timezone=True), server_default=func.now())

class PaymentWebhookEvent(Base):
    __tablename__ = 'payment_webhook_events'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    gateway_event_id: Mapped[str] = mapped_column(String(180), unique=True)
    event_type: Mapped[str] = mapped_column(String(100))
    payload_hash: Mapped[str] = mapped_column(String(64))
    processed: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(24), default='pending', index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str] = mapped_column(String(1000), default='')
    processed_at: Mapped[str | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lease_expires_at: Mapped[str | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lease_token: Mapped[str] = mapped_column(String(64), default='')
    received_at: Mapped[str] = mapped_column(DateTime(timezone=True), server_default=func.now())

class Notification(Base):
    __tablename__ = 'notifications'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), index=True)
    category: Mapped[str] = mapped_column(String(40), default='booking')
    title: Mapped[str] = mapped_column(String(180))
    message: Mapped[str] = mapped_column(String(1000))
    read_at: Mapped[str | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[str] = mapped_column(DateTime(timezone=True), server_default=func.now())


class OperationalJob(Base):
    """Database-backed outbox for durable operational work dispatch."""
    __tablename__ = 'operational_jobs'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    job_type: Mapped[str] = mapped_column(String(80), index=True)
    payload_json: Mapped[str] = mapped_column(Text, default='{}')
    status: Mapped[str] = mapped_column(String(24), default='pending', index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    available_at: Mapped[str] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    locked_until: Mapped[str | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str] = mapped_column(String(1000), default='')
    created_at: Mapped[str] = mapped_column(DateTime(timezone=True), server_default=func.now())
    completed_at: Mapped[str | None] = mapped_column(DateTime(timezone=True), nullable=True)
