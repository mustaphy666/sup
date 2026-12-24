"""Private throwaway accounts for people trying the product."""
import secrets
import threading
import uuid
from collections import Counter
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException

from app.auth.dependencies import get_current_user
from app.auth.schemas import AuthResponse
from app.core import config
from app.core.security import create_access_token, hash_password
from app.database import create_user, delete_old_demos
from tools.support_tools import DEMO_PREFIX, is_demo

router = APIRouter(tags=["Demo"])
_lock = threading.Lock()
_used = Counter()  # Kept in memory, so it assumes one server process.
_day = None


@router.post("/auth/demo", response_model=AuthResponse)
def start_demo():
    if not config.DEMO_ENABLED:
        raise HTTPException(status_code=404, detail="The demo is switched off.")
    delete_old_demos((datetime.now(timezone.utc) - timedelta(days=1)).isoformat())
    customer_id = f"{DEMO_PREFIX}{uuid.uuid4().hex.upper()}"
    user = create_user(
        email=f"{customer_id.lower()}@demo.invalid",
        customer_id=customer_id,
        # Nobody knows this password, so the token is the only way in.
        password_hash=hash_password(secrets.token_urlsafe(32)),
    )
    return AuthResponse(access_token=create_access_token(user["user_id"], minutes=config.DEMO_MINUTES))


@router.post("/auth/demo/staff", response_model=AuthResponse)
def demo_staff(current_user: dict = Depends(get_current_user)):
    """Let a demo visitor act as staff on their own records only."""
    if not is_demo(current_user["customer_id"]):
        raise HTTPException(status_code=403, detail="This is only for demo accounts.")
    return AuthResponse(access_token=create_access_token(
        current_user["user_id"], "demo_staff", config.DEMO_MINUTES))


def limit_message(customer_id):
    """Count one demo message. Returns the reason if it is over a limit."""
    global _day
    if not is_demo(customer_id):
        return None
    with _lock:
        today = datetime.now(timezone.utc).date()
        if today != _day:
            _used.clear()
            _day = today
        if _used[customer_id] >= config.DEMO_MESSAGES_PER_VISITOR:
            return "You've used all the messages in this demo. Start a new demo to continue."
        if _used["all"] >= config.DEMO_MESSAGES_PER_DAY:
            return "The demo has reached today's message limit. Please try again tomorrow."
        _used[customer_id] += 1
        _used["all"] += 1
    return None
