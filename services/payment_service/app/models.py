"""
Payment Service owns this table. `order_id` is stored as a plain UUID column with
NO foreign key to orders.id, even though both tables currently live in the same physical
Postgres instance (architecture.md D2). This is intentional: Payment Service doesn't own
the orders table, so it must not depend on it at the database level either — in a real
deployment these would be two separate databases, and a cross-database FK isn't even
possible. Referential integrity for order_id is the calling code's responsibility
(the Refund API verifies the order exists via the Order Service's HTTP API before it
ever asks Payment Service anything), not the database's.
"""
import enum
import uuid
from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, Enum, Numeric
from sqlalchemy.dialects.postgresql import UUID

from common.db import Base


class PaymentMethod(str, enum.Enum):
    UPI = "upi"
    CARD = "card"
    NETBANKING = "netbanking"
    COD = "cod"
    WALLET = "wallet"


class PaymentStatus(str, enum.Enum):
    CAPTURED = "captured"
    REFUNDED = "refunded"
    PARTIALLY_REFUNDED = "partially_refunded"


class Payment(Base):
    __tablename__ = "payments"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    order_id = Column(UUID(as_uuid=True), nullable=False, index=True)  # no FK — see module docstring
    amount_captured = Column(Numeric(10, 2), nullable=False)
    method = Column(Enum(PaymentMethod, name="payment_method"), nullable=False)
    status = Column(Enum(PaymentStatus, name="payment_status"), nullable=False, default=PaymentStatus.CAPTURED)
    # Whether a refund can go back to the original method (false for COD with no bank on
    # file) — feeds decision-matrix.md row 12 (Store Credit). Not used by any v1 decision
    # path yet (Store Credit is v2, per prd.md §7) but cheap to capture now at data-entry time.
    refund_method_available = Column(Boolean, nullable=False, default=True)
    captured_at = Column(DateTime, nullable=False, default=datetime.utcnow)
