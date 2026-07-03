import uuid

from fastapi import Depends, FastAPI
from sqlalchemy.orm import Session

from common.db import get_db
from common.errors import api_error
from services.order_service.app.models import Order, OrderItem
from services.order_service.app.schemas import (
    OrderCreateIn,
    OrderItemDetailOut,
    OrderOut,
)

app = FastAPI(title="Order Service")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/orders", response_model=OrderOut, status_code=201)
def create_order(payload: OrderCreateIn, db: Session = Depends(get_db)):
    order = Order(
        order_number=payload.order_number,
        customer_name=payload.customer_name,
        customer_email=payload.customer_email,
        status=payload.status,
        delivered_at=payload.delivered_at,
    )
    order.items = [
        OrderItem(
            category=item.category,
            item_name=item.item_name,
            item_price=item.item_price,
            quantity=item.quantity,
        )
        for item in payload.items
    ]
    db.add(order)
    db.commit()
    db.refresh(order)
    return order


@app.get("/orders/{order_id}", response_model=OrderOut)
def get_order(order_id: uuid.UUID, db: Session = Depends(get_db)):
    order = db.get(Order, order_id)
    if order is None:
        raise api_error(404, "ORDER_NOT_FOUND", f"No order with id {order_id}")
    return order


@app.get("/orders/{order_id}/items/{item_id}", response_model=OrderItemDetailOut)
def get_order_item_detail(order_id: uuid.UUID, item_id: uuid.UUID, db: Session = Depends(get_db)):
    order = db.get(Order, order_id)
    if order is None:
        raise api_error(404, "ORDER_NOT_FOUND", f"No order with id {order_id}")

    item = next((i for i in order.items if i.id == item_id), None)
    if item is None:
        raise api_error(404, "ITEM_NOT_FOUND", f"No item {item_id} on order {order_id}")

    return OrderItemDetailOut(
        order_id=order.id,
        item_id=item.id,
        category=item.category,
        item_name=item.item_name,
        item_price=item.item_price,
        quantity=item.quantity,
        order_status=order.status,
        delivered_at=order.delivered_at,
    )
