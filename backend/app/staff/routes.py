"""Staff sign-in, work queue and decisions. Customer tokens are never accepted here."""
import hmac
import logging
from dataclasses import dataclass
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt.exceptions import InvalidTokenError
from pydantic import BaseModel, Field, field_validator

from app.auth.schemas import AuthResponse, LoginRequest
from app.core import config
from app.core.security import create_access_token, decode_access_token
from app.database import decide, get_user_by_id, staff_queue
from tools.support_tools import (
    customer_record, customer_transactions, find_duplicates, is_demo,
)

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Staff"])
bearer = HTTPBearer()


@dataclass(frozen=True)
class Staff:
    email: str
    only_customer: str | None = None  # Set for demo visitors.


def current_staff(credentials: HTTPAuthorizationCredentials = Depends(bearer)) -> Staff:
    try:
        user = get_user_by_id(decode_access_token(credentials.credentials, "demo_staff")["sub"])
        if user and is_demo(user["customer_id"]):
            return Staff("Demo staff", user["customer_id"])
    except InvalidTokenError:
        pass
    try:
        email = decode_access_token(credentials.credentials, "staff")["sub"]
    except InvalidTokenError:
        email = ""
    # Changing or removing STAFF_EMAIL ends existing staff sessions.
    if not email or not config.STAFF_PASSWORD or email != config.STAFF_EMAIL:
        raise HTTPException(status_code=401, detail="Please sign in as staff.")
    return Staff(email)


@router.post("/auth/staff/login", response_model=AuthResponse)
async def staff_login(request: LoginRequest):
    if not config.STAFF_EMAIL or not config.STAFF_PASSWORD:
        raise HTTPException(status_code=503, detail="Staff sign-in is not set up on this server.")
    email_ok = hmac.compare_digest(request.email.strip().lower().encode(), config.STAFF_EMAIL.encode())
    password_ok = hmac.compare_digest(request.password.encode(), config.STAFF_PASSWORD.encode())
    if not (email_ok and password_ok):
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    return AuthResponse(access_token=create_access_token(config.STAFF_EMAIL, "staff"))


@router.get("/staff/queue")
def queue(staff: Staff = Depends(current_staff)):
    records = staff_queue(staff.only_customer)
    records["demo"] = staff.only_customer is not None
    for record in records["refunds"] + records["tickets"]:
        customer = customer_record(record["customer_id"]) or {}
        record["customer_name"] = customer.get("name", "Unknown customer")
        record["customer_email"] = customer.get("email", "")
    for refund in records["refunds"]:
        payment = next((t for t in customer_transactions(refund["customer_id"]) or []
                        if t["transaction_id"] == refund["transaction_id"]), None)
        refund["description"] = payment["description"] if payment else "Payment not found"
        refund["payment_date"] = payment["date"] if payment else None
        refund["possible_duplicates"] = (
            find_duplicates(refund["customer_id"], payment) if payment else []
        )
    return records


class RefundDecision(BaseModel):
    decision: Literal["approved", "rejected"]
    note: str = Field(max_length=500)

    @field_validator("note")
    @classmethod
    def note_required(cls, value):
        # The customer reads this, so a decision never arrives unexplained.
        if len(value.strip()) < 3:
            raise ValueError("Add a short note for the customer.")
        return value.strip()


class TicketDecision(RefundDecision):
    decision: Literal["resolved"]


def save(kind, record_id, request, staff):
    try:
        changed = decide(kind, record_id, request.decision, request.note, staff.email, staff.only_customer)
    except LookupError:
        raise HTTPException(status_code=404, detail=f"That {kind} was not found.")
    if not changed:
        raise HTTPException(status_code=409, detail=f"That {kind} has already been decided.")
    logger.info("staff_decision kind=%s decision=%s", kind, request.decision)
    return {"success": True, "status": request.decision}


@router.post("/staff/refunds/{refund_id}/decision")
def decide_refund(refund_id: str, request: RefundDecision, staff: Staff = Depends(current_staff)):
    return save("refund", refund_id, request, staff)


@router.post("/staff/tickets/{ticket_id}/decision")
def decide_ticket(ticket_id: str, request: TicketDecision, staff: Staff = Depends(current_staff)):
    return save("ticket", ticket_id, request, staff)
