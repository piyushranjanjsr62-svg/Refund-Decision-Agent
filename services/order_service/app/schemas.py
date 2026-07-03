"""Pydantic request/response contracts for Order Service — see docs/api-spec.md §2."""
import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from services.order_service.app.models import Category, OrderStatus


class OrderItemCreateIn(BaseModel):
    category: Category
    item_name: str
    item_price: Decimal
    quantity: int = 1


class OrderCreateIn(BaseModel):
    order_number: str
    customer_name: str
    customer_email: str
    status: OrderStatus = OrderStatus.PLACED
    delivered_at: datetime | None = None
    items: list[OrderItemCreateIn]


class OrderItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    category: Category
    item_name: str
    item_price: Decimal
    quantity: int


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    order_number: str
    customer_name: str
    customer_email: str
    status: OrderStatus
    delivered_at: datetime | None
    created_at: datetime
    items: list[OrderItemOut]


class OrderItemDetailOut(BaseModel):
    """Flattened order + item view — see api-spec.md §2 for why this exists as its own shape."""

    order_id: uuid.UUID
    item_id: uuid.UUID
    category: Category
    item_name: str
    item_price: Decimal
    quantity: int
    order_status: OrderStatus
    delivered_at: datetime | None
