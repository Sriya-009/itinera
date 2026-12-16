"""Opt-in PostgreSQL concurrency checks. Set TEST_POSTGRES_URL to a disposable database."""
import os
import threading
import pytest
from sqlalchemy import create_engine, update
from sqlalchemy.orm import sessionmaker

POSTGRES_URL=os.getenv('TEST_POSTGRES_URL','')
pytestmark=pytest.mark.skipif(not POSTGRES_URL.startswith(('postgresql://','postgresql+psycopg://')),
                              reason='Set TEST_POSTGRES_URL to run real PostgreSQL concurrency tests')


def test_postgres_compare_and_set_has_exactly_one_winner():
    from backend.models import Base, Payment, User
    engine=create_engine(POSTGRES_URL,pool_size=5,max_overflow=5)
    Base.metadata.create_all(engine)
    Session=sessionmaker(engine,expire_on_commit=False)
    with Session.begin() as db:
        user=User(email='m42-concurrency@example.invalid',password_hash='test-only')
        db.add(user); db.flush()
        payment=Payment(user_id=user.id,gateway_order_id='order-m42-concurrency',gateway_payment_id='',status='captured',amount_minor=10000,currency='INR',receipt='m42-concurrency-receipt')
        db.add(payment); db.flush(); payment_id=payment.id
    barrier=threading.Barrier(2); outcomes=[]
    def worker():
        with Session.begin() as db:
            barrier.wait(timeout=10)
            result=db.execute(update(Payment).where(Payment.id==payment_id,Payment.status=='captured').values(status='fulfillment_processing'))
            outcomes.append(result.rowcount)
    threads=[threading.Thread(target=worker) for _ in range(2)]
    [t.start() for t in threads]; [t.join(timeout=20) for t in threads]
    assert sorted(outcomes)==[0,1]
    with Session.begin() as db:
        db.delete(db.get(Payment,payment_id)); db.query(User).filter(User.email=='m42-concurrency@example.invalid').delete()
    engine.dispose()


def test_postgres_webhook_lease_claim_has_one_owner():
    from datetime import datetime, timezone, timedelta
    from backend.models import Base, PaymentWebhookEvent
    engine=create_engine(POSTGRES_URL,pool_size=5,max_overflow=5)
    Base.metadata.create_all(engine); Session=sessionmaker(engine,expire_on_commit=False)
    event_id='m5-webhook-lease-concurrency'
    with Session.begin() as db:
        db.query(PaymentWebhookEvent).filter_by(gateway_event_id=event_id).delete()
        db.add(PaymentWebhookEvent(gateway_event_id=event_id,event_type='payment.captured',payload_hash='a'*64,status='pending'))
    barrier=threading.Barrier(2); outcomes=[]
    def worker(token):
        with Session.begin() as db:
            barrier.wait(timeout=10)
            result=db.execute(update(PaymentWebhookEvent).where(
                PaymentWebhookEvent.gateway_event_id==event_id,
                PaymentWebhookEvent.processed.is_(False),
                PaymentWebhookEvent.status=='pending'
            ).values(status='processing',lease_token=token,lease_expires_at=datetime.now(timezone.utc)+timedelta(minutes=5)))
            outcomes.append(result.rowcount)
    threads=[threading.Thread(target=worker,args=(f'token-{i}',)) for i in range(2)]
    [t.start() for t in threads]; [t.join(timeout=20) for t in threads]
    assert sorted(outcomes)==[0,1]
    with Session.begin() as db: db.query(PaymentWebhookEvent).filter_by(gateway_event_id=event_id).delete()
    engine.dispose()


def test_postgres_partial_refund_reservations_do_not_exceed_payment():
    from backend.models import Base, Payment, Refund, User
    engine=create_engine(POSTGRES_URL,pool_size=5,max_overflow=5)
    Base.metadata.create_all(engine); Session=sessionmaker(engine,expire_on_commit=False)
    email='m5-refund-race@example.invalid'
    with Session.begin() as db:
        db.query(User).filter_by(email=email).delete()
        user=User(email=email,password_hash='test-only'); db.add(user); db.flush()
        payment=Payment(user_id=user.id,gateway_order_id='order-m5-refund-race',gateway_payment_id='pay-m5-refund-race',status='captured',amount_minor=10000,currency='INR',receipt='m5-refund-race')
        db.add(payment); db.flush(); payment_id=payment.id
    barrier=threading.Barrier(2); outcomes=[]
    def reserve(idx):
        with Session.begin() as db:
            barrier.wait(timeout=10)
            payment=db.query(Payment).filter(Payment.id==payment_id).with_for_update().one()
            reserved=sum(x.amount_minor for x in db.query(Refund).filter(Refund.payment_id==payment_id,Refund.status.in_(['requesting','pending','processed','manual_review_required'])).all())
            if reserved+6000 <= payment.amount_minor:
                db.add(Refund(payment_id=payment_id,status='pending',amount_minor=6000,reason='concurrency test',idempotency_key=f'm5-refund-idem-{idx}',request_key=f'm5-refund-request-{idx}'))
                outcomes.append('reserved')
            else: outcomes.append('rejected')
    threads=[threading.Thread(target=reserve,args=(i,)) for i in range(2)]
    [t.start() for t in threads]; [t.join(timeout=20) for t in threads]
    assert sorted(outcomes)==['rejected','reserved']
    with Session.begin() as db:
        db.query(Refund).filter(Refund.payment_id==payment_id).delete()
        db.query(Payment).filter(Payment.id==payment_id).delete()
        db.query(User).filter(User.email==email).delete()
    engine.dispose()
