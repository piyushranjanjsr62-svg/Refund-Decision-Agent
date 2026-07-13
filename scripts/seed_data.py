"""
Synthetic seed data for local/demo use (prd.md M1). Inserts directly via SQLAlchemy rather
than through the HTTP APIs, since seeding is a one-time data-setup step, not a flow the
running services need to expose.

One order per reachable decision-matrix.md row (row_1b, row_4, row_5, row_8, row_10, row_11,
row_13) so the full policy path can be exercised end-to-end just by pointing
POST /refund-requests at each printed order_id/order_item_id. row_1 (invalid order) needs no
seed data - any order_id that doesn't exist already demonstrates it.

Run with: python scripts/seed_data.py
"""
from datetime import datetime, timedelta
from decimal import Decimal

from common.db import Base, SessionLocal, engine
from services.order_service.app.models import Category, Order, OrderItem, OrderStatus
from services.payment_service.app.models import Payment, PaymentMethod, PaymentStatus

Base.metadata.create_all(bind=engine)  # no-op if alembic already ran; safe either way

db = SessionLocal()

SCENARIOS = [
    dict(
        label="row_13 approve_refund (Apparel, damaged, well within window, low price)",
        order_number="DEMO-001",
        category=Category.APPAREL_LIFESTYLE,
        item_name="Cotton Shirt",
        item_price=Decimal("1200"),
        days_ago=5,
        payment_status=PaymentStatus.CAPTURED,
    ),
    dict(
        label="row_11 exchange (Apparel, size/fit)",
        order_number="DEMO-002",
        category=Category.APPAREL_LIFESTYLE,
        item_name="Running Shoes",
        item_price=Decimal("2500"),
        days_ago=3,
        payment_status=PaymentStatus.CAPTURED,
    ),
    dict(
        label="row_10 replacement (Small Electronics, terminal action is replacement-only)",
        order_number="DEMO-003",
        category=Category.SMALL_ELECTRONICS,
        item_name="Wireless Earbuds",
        item_price=Decimal("3500"),
        days_ago=4,
        payment_status=PaymentStatus.CAPTURED,
    ),
    dict(
        label="row_4 reject_refund (Apparel, delivered outside the 10-day window)",
        order_number="DEMO-004",
        category=Category.APPAREL_LIFESTYLE,
        item_name="Denim Jacket",
        item_price=Decimal("3200"),
        days_ago=15,
        payment_status=PaymentStatus.CAPTURED,
    ),
    dict(
        label="row_5 request_evidence (Apparel, within window, no evidence yet)",
        order_number="DEMO-005",
        category=Category.APPAREL_LIFESTYLE,
        item_name="Backpack",
        item_price=Decimal("1800"),
        days_ago=2,
        payment_status=PaymentStatus.CAPTURED,
    ),
    dict(
        label="row_8 manual_review (Apparel, item price over the 4000 high-value threshold)",
        order_number="DEMO-006",
        category=Category.APPAREL_LIFESTYLE,
        item_name="Leather Jacket",
        item_price=Decimal("4500"),
        days_ago=3,
        payment_status=PaymentStatus.CAPTURED,
    ),
    dict(
        label="row_1b manual_review (order valid, payment NOT captured -> data inconsistency)",
        order_number="DEMO-007",
        category=Category.APPAREL_LIFESTYLE,
        item_name="Wool Sweater",
        item_price=Decimal("2200"),
        days_ago=3,
        payment_status=PaymentStatus.REFUNDED,
    ),
]

print(f"Seeding {len(SCENARIOS)} demo orders into {engine.url.database}...\n")

for s in SCENARIOS:
    order = Order(
        order_number=s["order_number"],
        customer_name="Demo Customer",
        customer_email="demo.customer@example.com",
        status=OrderStatus.DELIVERED,
        delivered_at=datetime.utcnow() - timedelta(days=s["days_ago"]),
    )
    item = OrderItem(
        category=s["category"],
        item_name=s["item_name"],
        item_price=s["item_price"],
        quantity=1,
    )
    order.items = [item]
    db.add(order)
    db.flush()  # assigns order.id / item.id without committing yet

    payment = Payment(
        order_id=order.id,
        amount_captured=s["item_price"],
        method=PaymentMethod.UPI,
        status=s["payment_status"],
    )
    db.add(payment)
    db.commit()

    print(f"[{s['order_number']}] {s['label']}")
    print(f"  order_id={order.id}")
    print(f"  order_item_id={item.id}\n")

db.close()
print("Done. Use these order_id/order_item_id pairs in POST /refund-requests.")
print("Tip: row_1 (invalid order) needs no seed - send any random UUID as order_id/order_item_id.")
