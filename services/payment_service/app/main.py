import uuid

from fastapi import Depends, FastAPI
from sqlalchemy.orm import Session

from common.db import get_db
from common.errors import api_error
from services.payment_service.app.models import Payment
from services.payment_service.app.schemas import PaymentCreateIn, PaymentOut

app = FastAPI(title="Payment Service")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/payments", response_model=PaymentOut, status_code=201)
def create_payment(payload: PaymentCreateIn, db: Session = Depends(get_db)):
    payment = Payment(**payload.model_dump())
    db.add(payment)
    db.commit()
    db.refresh(payment)
    return payment


@app.get("/payments/by-order/{order_id}", response_model=PaymentOut)
def get_payment_by_order(order_id: uuid.UUID, db: Session = Depends(get_db)):
    payment = db.query(Payment).filter(Payment.order_id == order_id).first()
    if payment is None:
        raise api_error(404, "PAYMENT_NOT_FOUND", f"No payment found for order {order_id}")
    return payment
