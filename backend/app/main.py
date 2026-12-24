import os
from contextlib import asynccontextmanager

from dotenv import load_dotenv

load_dotenv()
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from app.auth.dependencies import get_current_user
from app.services.llm_service import llm_service
from memory.conversation_memory import conversation_memory
from app.database import init_database, confirm_policy_review
from app.rag.policy import OFFER, REVIEW_COMMAND
from app.auth.routes import router as auth_router
from app.demo import limit_message, router as demo_router
from app.staff.routes import router as staff_router
from tools.support_tools import is_demo, open_transfer_dispute, request_refund
import hashlib
import re
import time
from collections import defaultdict, deque


# ============================================================
# APP
# ============================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_database()
    yield


app = FastAPI(
    title="SupportFlow AI",
    version="1.0.0",
    lifespan=lifespan,
)

from app.core.logging_config import configure_logging

configure_logging()

import logging

logger = logging.getLogger(__name__)
logger.info("SupportFlow AI application started")
# ============================================================
# CORS
# ============================================================
frontend_origins = os.getenv("FRONTEND_URL", "")

allowed_origins = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "https://sup-frontend-three.vercel.app",
]

allowed_origins.extend(
    origin.strip().rstrip("/")
    for origin in frontend_origins.split(",")
    if origin.strip()
)

app.include_router(auth_router)
app.include_router(staff_router)
app.include_router(demo_router)
request_tracker = defaultdict(deque)

@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    if request.method == "OPTIONS":
        return await call_next(request)

    path = request.url.path

    client_ip = request.client.host if request.client else "unknown"
    # Behind a host such as Render every visitor can share one address, so signed-in
    # requests are counted per session instead.
    session = request.headers.get("authorization")
    caller = hashlib.sha256(session.encode()).hexdigest() if session else client_ip

    if path == "/auth/me":
        limit = 60
    elif path == "/auth/demo":
        limit, caller = 30, client_ip
    elif path.startswith("/auth/"):
        # Sign-in attempts always count by address, whatever headers they carry.
        limit, caller = 10, client_ip
    elif path == "/chat":
        limit = 20
    else:
        return await call_next(request)

    key = f"{caller}:{path}"

    now = time.time()
    window = 60

    requests = request_tracker[key]

    while requests and now - requests[0] > window:
        requests.popleft()

    if len(requests) >= limit:
        return JSONResponse(
            status_code=429,
            content={
                "success": False,
                "error": "Too many requests. Please try again later."
            }
        )

    requests.append(now)

    return await call_next(request)


# Added last so it is outermost: rate-limit replies need these headers too.
app.add_middleware(

    CORSMiddleware,
    allow_origins=list(set(allowed_origins)),
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request, exc):
    return JSONResponse(
        status_code=422,
        content={
            "success": False,
            "error": "Invalid request data.",
            "details": jsonable_encoder(exc.errors(), custom_encoder={ValueError: str}),
        },
    )

# ============================================================
# REQUEST / RESPONSE MODELS
# ============================================================

class ChatRequest(BaseModel):
    conversation_id: str = Field(min_length=1, max_length=100)
    message: str = Field(min_length=1, max_length=5000)


class ChatResponse(BaseModel):
    customer_id: str
    conversation_id: str
    response: str
    actions: list[str] = Field(default_factory=list)
    review_offered: bool = False
    confirm: str | None = None


# ============================================================
# ROOT
# ============================================================

@app.get("/")
async def root():

    return {
        "status": "online",
        "service": "SupportFlow AI",
        "version": "0.6.0",
    }


# ============================================================
# CHAT
# ============================================================

@app.post("/chat", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    current_user: dict = Depends(get_current_user),
):

    customer_id = current_user["customer_id"]
    conversation_id = request.conversation_id
    customer_message = request.message

    if customer_message.strip().casefold() == REVIEW_COMMAND.casefold():
        receipt = confirm_policy_review(customer_id, conversation_id, REVIEW_COMMAND)
        if not receipt:
            logger.info("policy_review outcome=no_pending_offer")
            raise HTTPException(status_code=409, detail="No pending review offer in this chat.")
        logger.info("policy_review outcome=ticket_created")
        return ChatResponse(
            customer_id=customer_id, conversation_id=conversation_id,
            response=receipt, actions=["Used tool: create_support_ticket"],
        )

    # Only the customer's own words can submit a refund or dispute, never the model.
    command = re.fullmatch(r"\s*confirm (refund|dispute) (TXN\w+)\s*\.?\s*", customer_message, re.I)
    if command:
        kind, transaction_id = command[1].lower(), command[2].upper()
        conversation_memory.save_message(conversation_id, customer_id, "user", customer_message)
        if kind == "refund":
            outcome = request_refund(customer_id, transaction_id, "Confirmed by the customer in chat.")
        else:
            outcome = open_transfer_dispute(customer_id, transaction_id)
        if outcome["success"] and kind == "refund":
            record = outcome["refund"]
            reply = (f"Refund request {record['refund_id']} for {transaction_id} was submitted and is "
                     f"{record['status']}. It still needs review, so no money has been returned yet.")
        elif outcome["success"]:
            record = outcome["ticket"]
            reply = (f"Your dispute for {transaction_id} was sent to our team. "
                     f"Ticket {record['ticket_id']} ({record['status']}).")
        else:
            reply = f"I couldn't submit that {kind}. {outcome['error']}"
        logger.info("money_action kind=%s submitted=%d", kind, outcome["success"])
        conversation_memory.save_message(conversation_id, customer_id, "assistant", reply)
        return ChatResponse(
            customer_id=customer_id, conversation_id=conversation_id, response=reply,
            actions=[f"Submitted {kind}"] if outcome["success"] else [],
        )

    if limit := limit_message(customer_id):
        return ChatResponse(customer_id=customer_id, conversation_id=conversation_id, response=limit)

    # --------------------------------------------------------
    # GET PREVIOUS CONVERSATION
    # --------------------------------------------------------

    history = conversation_memory.get_history(
        conversation_id=conversation_id,
        customer_id=customer_id,
        limit=20,
    )

    # --------------------------------------------------------
    # SAVE USER MESSAGE
    # --------------------------------------------------------

    question_id = conversation_memory.save_message(
        conversation_id=conversation_id,
        customer_id=customer_id,
        role="user",
        content=customer_message,
    )

    # --------------------------------------------------------
    # RUN AI AGENT
    # --------------------------------------------------------

    result = await llm_service.generate_response(
        customer_id=customer_id,
        customer_message=customer_message,
        conversation_history=history,
    )

    # --------------------------------------------------------
    # EXTRACT RESULT
    # --------------------------------------------------------

    response_text = result["response"]
    review_offered = result.get("review_offered", False)
    if review_offered:
        response_text += "\n\n" + OFFER
    actions = result.get("actions", [])

    # --------------------------------------------------------
    # SAVE ASSISTANT MESSAGE
    # --------------------------------------------------------

    conversation_memory.save_message(
        conversation_id=conversation_id,
        customer_id=customer_id,
        role="assistant",
        content=response_text,
        review_for=question_id if review_offered else None,
    )

    # --------------------------------------------------------
    # RETURN
    # --------------------------------------------------------

    return ChatResponse(
        customer_id=customer_id,
        conversation_id=conversation_id,
        response=response_text,
        actions=actions,
        review_offered=review_offered,
        confirm=result.get("confirm"),
    )

@app.get("/auth/me")
async def get_authenticated_user(
    current_user: dict = Depends(get_current_user)
):
    return {
        "user_id": current_user["user_id"],
        "email": current_user["email"],
        "customer_id": current_user["customer_id"],
        "demo": is_demo(current_user["customer_id"]),
    }
@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "application": "SupportFlow AI",
        "version": "1.0.0"
    }
# ============================================================
# GET CONVERSATION
# ============================================================
@app.get("/customers/{customer_id}/refunds")
async def get_refunds(
    customer_id: str,
    current_user: dict = Depends(get_current_user),
):
    if customer_id != current_user["customer_id"]:
        raise HTTPException(
            status_code=403,
            detail="You cannot access another customer's refunds.",
        )

    return llm_service.execute_tool(
        "get_customer_refunds",
        {"customer_id": current_user["customer_id"]},
        current_user["customer_id"],
    )


@app.get("/customers/{customer_id}/tickets")
async def get_tickets(
    customer_id: str,
    current_user: dict = Depends(get_current_user),
):
    if customer_id != current_user["customer_id"]:
        raise HTTPException(
            status_code=403,
            detail="You cannot access another customer's tickets.",
        )

    return llm_service.execute_tool(
        "get_customer_tickets",
        {"customer_id": customer_id},
        customer_id,
    )
@app.get("/conversations/{conversation_id}")
async def get_conversation(
    conversation_id: str,
    current_user: dict = Depends(get_current_user),
):
    customer_id = current_user["customer_id"]

    history = conversation_memory.get_history(
        conversation_id=conversation_id,
        customer_id=customer_id,
        limit=100,
    )

    return {
        "conversation_id": conversation_id,
        "customer_id": customer_id,
        "messages": history,
    }

    
# ============================================================
# CUSTOMER
# ============================================================

@app.get("/customers/{customer_id}")
async def get_customer(
    customer_id: str,
    current_user: dict = Depends(get_current_user),
):
    if customer_id != current_user["customer_id"]:
        raise HTTPException(
            status_code=403,
            detail="You cannot access another customer's information.",
        )

    authenticated_customer_id = current_user["customer_id"]

    customer = llm_service.execute_tool(
        "check_customer",
        {"customer_id": authenticated_customer_id},
        authenticated_customer_id,
    )

    transactions = llm_service.execute_tool(
        "get_transactions",
        {"customer_id": authenticated_customer_id},
        authenticated_customer_id,
    )

    return {
        "customer": customer,
        "transactions": transactions,
    }

   
# ============================================================
# DELETE CONVERSATION
# ============================================================

@app.delete("/conversations/{conversation_id}")
async def delete_conversation(
    conversation_id: str,
    current_user: dict = Depends(get_current_user),
):
    customer_id = current_user["customer_id"]

    conversation_memory.clear_conversation(
        conversation_id=conversation_id,
        customer_id=customer_id,
    )

    return {
        "success": True,
        "conversation_id": conversation_id,
        "message": "Conversation cleared.",
    }
