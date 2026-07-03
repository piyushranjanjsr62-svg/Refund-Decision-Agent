"""
Order Service owns these two tables. `orders` is the header (one row per order placed);
`order_items` is the detail table — one row per line item. Decisions attach to an
order_item_id, not an order_id, because decision-matrix.md scopes every decision to a
single line item (an order can have one item approved and another rejected).

v1 seeds only ever create one OrderItem per Order (see prd.md §4 scope), but the table
split exists from day one so that constraint is a *data* choice, not a *schema* limitation.
"""
import enum
import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, Enum, ForeignKey, Integer, Numeric, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from common.db import Base


class OrderStatus(str, enum.Enum):
    PLACED = "placed"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"


class Category(str, enum.Enum):
    """Matches the two categories in scope for v1 — see decision-matrix.md §3 and prd.md §4."""
    APPAREL_LIFESTYLE = "apparel_lifestyle"
    SMALL_ELECTRONICS = "small_electronics"


class Order(Base):
    __tablename__ = "orders"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    order_number = Column(String, unique=True, nullable=False, index=True)
    customer_name = Column(String, nullable=False)
    customer_email = Column(String, nullable=False)
    status = Column(Enum(OrderStatus, name="order_status"), nullable=False, default=OrderStatus.PLACED)
    delivered_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    items = relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")


class OrderItem(Base):
    __tablename__ = "order_items"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # Real FK: OrderItem and Order are owned by the same service, so a DB-level
    # foreign key is fine here — this is intra-service, not cross-service.
    order_id = Column(UUID(as_uuid=True), ForeignKey("orders.id"), nullable=False, index=True)
    category = Column(Enum(Category, name="category"), nullable=False)
    item_name = Column(String, nullable=False)
    item_price = Column(Numeric(10, 2), nullable=False)
    quantity = Column(Integer, nullable=False, default=1)

    order = relationship("Order", back_populates="items")
