"""Pydantic request/response contracts for Payment Service — see docs/api-spec.md §3."""
import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from services.payment_service.app.models import PaymentMethod, PaymentStatus


class PaymentCreateIn(BaseModel):
    order_id: uuid.UUID
    amount_captured: Decimal
    method: PaymentMethod
    status: PaymentStatus = PaymentStatus.CAPTURED
    refund_method_available: bool = True


class PaymentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    order_id: uuid.UUID
    amount_captured: Decimal
    method: PaymentMethod
    status: PaymentStatus
    refund_method_available: bool
    captured_at: datetime
