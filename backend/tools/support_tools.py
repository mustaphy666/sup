import uuid
import sqlite3
from datetime import date, timedelta
from app.database import (
    create_refund,
    refund_active,
    refund_exists,
    create_ticket,
    create_dispute_ticket,
    dispute_ticket,
    get_refunds,
    get_tickets,
)


# Placeholder business rule. Keep refund_policy.txt in step when changing it.
REFUND_WINDOW_DAYS = 14

# Placeholder business rule. Keep transfer_policy.txt in step when changing it.
REVERSAL_DAYS = 3


def days_ago(days: int) -> str:
    """Demo payment dates stay relative to startup so the window can be shown."""
    return (date.today() - timedelta(days=days)).isoformat()


CUSTOMERS = {
    "CUST001": {
        "customer_id": "CUST001",
        "name": "Tunde Bello",
        "email": "tunde@example.com",
        "plan": "Premium",
        "status": "active",
    },
    "CUST002": {
        "customer_id": "CUST002",
        "name": "Amaka Okafor",
        "email": "amaka@example.com",
        "plan": "Basic",
        "status": "active",
    },
}


def sample_transactions():
    """Fresh records with dates counted back from today."""
    return {
        "CUST001": [
            {
                "transaction_id": "TXN1001",
                "amount": 15000.00,
                "currency": "₦",
                "description": "Premium Subscription",
                "date": days_ago(4),
                "status": "completed",
            },
            {
                "transaction_id": "TXN1002",
                "amount": 15000.00,
                "currency": "₦",
                "description": "Premium Subscription",
                "date": days_ago(4),
                "status": "completed",
            },
            {
                "transaction_id": "TXN1003",
                "amount": 3500.00,
                "currency": "₦",
                "description": "Additional Storage",
                "date": days_ago(2),
                "status": "completed",
            },
            {
                "transaction_id": "TXN1004",
                "amount": 15000.00,
                "currency": "₦",
                "description": "Premium Subscription",
                "date": days_ago(34),
                "status": "completed",
            },
            {
                "transaction_id": "TXN1005",
                "kind": "transfer",
                "amount": 25000.00,
                "currency": "₦",
                "description": "Transfer to account ending 4821",
                "date": days_ago(1),
                "status": "failed",
                "debited": True,
                "reversed": False,
            },
            {
                "transaction_id": "TXN1006",
                "kind": "transfer",
                "amount": 40000.00,
                "currency": "₦",
                "description": "Transfer to account ending 7730",
                "date": days_ago(6),
                "status": "failed",
                "debited": True,
                "reversed": False,
            },
            {
                "transaction_id": "TXN1007",
                "kind": "transfer",
                "amount": 8000.00,
                "currency": "₦",
                "description": "Transfer to account ending 4821",
                "date": days_ago(9),
                "status": "failed",
                "debited": True,
                "reversed": True,
            },
            {
                "transaction_id": "TXN1008",
                "kind": "transfer",
                "amount": 12000.00,
                "currency": "₦",
                "description": "Transfer to account ending 1195",
                "date": days_ago(0),
                "status": "pending",
                "debited": True,
                "reversed": False,
            },
        ],
        "CUST002": [
            {
                "transaction_id": "TXN2001",
                "amount": 5000.00,
                "currency": "₦",
                "description": "Basic Subscription",
                "date": days_ago(4),
                "status": "completed",
            }
        ],
    }


TRANSACTIONS = sample_transactions()

# Each demo visitor gets a private copy of Tunde's account under an ID like this.
DEMO_PREFIX = "DEMO-"


def is_demo(customer_id: str) -> bool:
    return customer_id.startswith(DEMO_PREFIX)


def customer_record(customer_id: str):
    if is_demo(customer_id):
        return {**CUSTOMERS["CUST001"], "customer_id": customer_id}
    return CUSTOMERS.get(customer_id)


def customer_transactions(customer_id: str):
    """Payments for a customer, or None if the customer is unknown."""
    if is_demo(customer_id):
        # Built on each call, so the 3-day examples stay true on a long-running server.
        return sample_transactions()["CUST001"]
    return TRANSACTIONS.get(customer_id)


DUPLICATE_REFUNDED = (
    "This is the remaining copy of a repeated charge. The extra payment already "
    "has a refund request, so this one is treated as the genuine purchase."
)


def window_error(transaction: dict):
    """Why this payment cannot be refunded by kind or date, or None if it can."""
    if transaction.get("kind") == "transfer":
        return "Transfers are handled by reversal or dispute, not as purchase refunds."
    try:
        age = (date.today() - date.fromisoformat(transaction["date"])).days
    except (KeyError, TypeError, ValueError):
        return "The payment date could not be confirmed."
    if age > REFUND_WINDOW_DAYS:
        return f"The {REFUND_WINDOW_DAYS}-day refund window for this payment has passed."
    return None


def find_duplicates(customer_id: str, transaction: dict):
    """IDs of other completed charges with the same amount, item and date."""
    keys = ("amount", "currency", "description", "date")
    if not all(transaction.get(key) for key in keys):
        return []
    return [
        other["transaction_id"]
        for other in (customer_transactions(customer_id) or [])
        if other["transaction_id"] != transaction["transaction_id"]
        and other["status"] == "completed"
        and all(other.get(key) == transaction[key] for key in keys)
    ]


def last_copy(customer_id: str, transaction: dict):
    """True when every other copy of a repeated charge has a refund request."""
    others = find_duplicates(customer_id, transaction)
    return bool(others) and all(refund_active(customer_id, t) for t in others)


def check_customer(customer_id: str):

    customer = customer_record(customer_id)

    if not customer:
        return {
            "success": False,
            "error": "Customer not found",
        }

    return {
        "success": True,
        "customer": customer,
    }


def get_transactions(customer_id: str):

    transactions = customer_transactions(customer_id)

    if transactions is None:
        return {
            "success": False,
            "error": "Customer not found",
        }

    return {
        "success": True,
        "transactions": [
            {**txn, "possible_duplicates": duplicates}
            if (duplicates := find_duplicates(customer_id, txn)) else txn
            for txn in transactions
        ],
    }


def check_refund_eligibility(
    customer_id: str,
    transaction_id: str,
):

    transactions = (customer_transactions(customer_id) or [])

    transaction = next(
        (
            txn
            for txn in transactions
            if txn["transaction_id"] == transaction_id
        ),
        None,
    )

    if not transaction:
        return {
            "success": False,
            "eligible": False,
            "reason": "Transaction not found.",
        }

    if transaction.get("kind") == "transfer" and (error := window_error(transaction)):
        return {"success": True, "eligible": False, "reason": error}

    if transaction["status"] != "completed":
        return {
            "success": True,
            "eligible": False,
            "reason": "Only completed transactions can be refunded.",
        }

    if error := window_error(transaction):
        return {"success": True, "eligible": False, "reason": error}

    if refund_exists(customer_id, transaction_id):
        return {
            "success": True,
            "eligible": False,
            "reason": "A refund request already exists for this transaction.",
        }

    if last_copy(customer_id, transaction):
        return {"success": True, "eligible": False, "reason": DUPLICATE_REFUNDED}

    return {
        "success": True,
        "eligible": True,
        "reason": "Transaction is eligible for refund review.",
        "transaction": transaction,
        "possible_duplicates": find_duplicates(customer_id, transaction),
    }


def request_refund(
    customer_id: str,
    transaction_id: str,
    reason: str,
):
    transactions = (customer_transactions(customer_id) or [])

    transaction = next(
        (
            txn
            for txn in transactions
            if txn["transaction_id"] == transaction_id
        ),
        None,
    )

    if not transaction:
        return {
            "success": False,
            "error": "Transaction not found.",
        }

    if transaction.get("kind") == "transfer" and (error := window_error(transaction)):
        return {"success": False, "error": error}

    if transaction["status"] != "completed":
        return {
            "success": False,
            "error": "Only completed transactions can be refunded.",
        }

    if error := window_error(transaction):
        return {"success": False, "error": error}

    # Check whether this customer already requested a refund.
    if refund_exists(customer_id, transaction_id):
        return {
            "success": False,
            "error": "A refund request already exists for this transaction.",
        }

    # Generate a unique refund ID.
    refund_id = f"REFUND-{uuid.uuid4().hex[:12].upper()}"

    try:
        refund = create_refund(
            refund_id=refund_id,
            customer_id=customer_id,
            transaction_id=transaction_id,
            amount=transaction["amount"],
            currency=transaction["currency"],
            reason=reason,
            duplicate_ids=find_duplicates(customer_id, transaction),
        )

        if refund is None:
            return {"success": False, "error": DUPLICATE_REFUNDED}

        return {
            "success": True,
            "message": "Refund request created successfully.",
            "refund": refund,
        }

    except sqlite3.IntegrityError:
        # Another request may have inserted the refund first.
        if refund_exists(customer_id, transaction_id):
            return {
                "success": False,
                "error": "A refund request already exists for this transaction.",
            }

        raise 


def create_support_ticket(
    customer_id: str,
    issue: str,
):

    ticket = create_ticket(
        ticket_id=f"TICKET-{str(uuid.uuid4()).upper()}",
        customer_id=customer_id,
        issue=issue,
    )

    return {
        "success": True,
        "message": "Support ticket created successfully.",
        "ticket": ticket,
    }


def get_customer_refunds(customer_id: str):

    return {
        "success": True,
        "refunds": get_refunds(customer_id),
    }


def get_customer_tickets(customer_id: str):

    return {
        "success": True,
        "tickets": get_tickets(customer_id),
    }


def check_failed_transfer(customer_id: str, transaction_id: str):
    """Work out what should happen to a transfer from its record alone."""
    transfer = next(
        (t for t in (customer_transactions(customer_id) or [])
         if t["transaction_id"] == transaction_id and t.get("kind") == "transfer"),
        None,
    )
    if not transfer:
        return {"success": False, "error": "Transfer not found."}

    label = f"{transaction_id} ({transfer['currency']}{transfer['amount']:,.2f})"
    result = {"success": True, "transaction_id": transaction_id, "can_dispute": False}
    if transfer["status"] == "completed":
        return result | {"state": "completed", "message": f"{label} was completed."}
    if transfer["status"] == "pending":
        return result | {"state": "pending", "message": (
            f"{label} is still pending. Please don't send it again until the status changes.")}
    if transfer["status"] != "failed":
        return result | {"state": "unknown", "message": f"{label} has status {transfer['status']}."}
    if not transfer.get("debited"):
        return result | {"state": "not_debited", "message": f"{label} failed and your account was not debited."}
    if transfer.get("reversed"):
        return result | {"state": "reversed", "message": f"{label} failed and the money has been reversed to your account."}
    ticket = dispute_ticket(customer_id, transaction_id)
    if ticket and ticket["status"] == "resolved":
        return result | {"state": "dispute_closed", "message": (
            f"{label} failed and our team closed the investigation. Their note: {ticket['staff_note']}")}
    if ticket:
        return result | {"state": "disputed", "message": (
            f"{label} failed and is already under investigation. Ticket {ticket['ticket_id']} ({ticket['status']}).")}

    sent = date.fromisoformat(transfer["date"])
    due = sent + timedelta(days=REVERSAL_DAYS)
    if date.today() <= due:
        return result | {"state": "waiting", "message": (
            f"{label} failed after your account was debited. The reversal is normally completed by {due.isoformat()}.")}
    return result | {"state": "overdue", "can_dispute": True, "message": (
        f"{label} failed after your account was debited and has not been reversed. "
        f"It was expected by {due.isoformat()}, so it can now be disputed.")}


def open_transfer_dispute(customer_id: str, transaction_id: str):
    """Open one dispute ticket for an overdue reversal."""
    check = check_failed_transfer(customer_id, transaction_id)
    if not check["success"] or not check["can_dispute"]:
        return {"success": False, "error": check.get("message") or check["error"]}
    ticket = create_dispute_ticket(
        f"TICKET-{str(uuid.uuid4()).upper()}", customer_id, transaction_id, check["message"]
    )
    if ticket is None:
        return {"success": False, "error": "This transfer is already under investigation."}
    return {"success": True, "ticket": ticket}
