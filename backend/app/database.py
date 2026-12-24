import sqlite3
from contextlib import closing
from pathlib import Path
from datetime import datetime, timezone
import uuid
import os

DB_PATH = Path(
    os.getenv(
        "DATABASE_PATH",
        str(Path(__file__).resolve().parent.parent / "supportflow.db")
    )
)

DB_PATH.parent.mkdir(parents=True, exist_ok=True)


def get_connection():
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def init_database():
    conn = get_connection()

    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS refunds (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            refund_id TEXT UNIQUE NOT NULL,
            customer_id TEXT NOT NULL,
            transaction_id TEXT NOT NULL,
            amount REAL NOT NULL,
            currency TEXT NOT NULL,
            reason TEXT NOT NULL,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    cursor.execute("""
    CREATE UNIQUE INDEX IF NOT EXISTS
    idx_refunds_customer_transaction
    ON refunds(customer_id, transaction_id)
""")

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS support_tickets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ticket_id TEXT UNIQUE NOT NULL,
            customer_id TEXT NOT NULL,
            issue TEXT NOT NULL,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id TEXT PRIMARY KEY,
            email TEXT UNIQUE NOT NULL,
            customer_id TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)

    # Staff decisions were added later, so older databases need the columns.
    for table in ("refunds", "support_tickets"):
        existing = {row["name"] for row in cursor.execute(f"PRAGMA table_info({table})")}
        for column in ("staff_note", "decided_by", "decided_at"):
            if column not in existing:
                cursor.execute(f"ALTER TABLE {table} ADD COLUMN {column} TEXT")

    conn.commit()
    conn.close()


def create_refund(
    refund_id,
    customer_id,
    transaction_id,
    amount,
    currency,
    reason,
    duplicate_ids=(),
):
    """Save a refund. Returns None if it would refund every copy of a repeated charge."""
    conn = get_connection()

    created_at = datetime.now(timezone.utc).isoformat()

    try:
        conn.execute("BEGIN IMMEDIATE")

        # Checked inside the write lock so parallel requests cannot both pass.
        if duplicate_ids:
            marks = ",".join("?" * len(duplicate_ids))
            refunded = conn.execute(
                f"SELECT COUNT(*) FROM refunds WHERE customer_id = ? "
                f"AND status != 'rejected' AND transaction_id IN ({marks})",
                (customer_id, *duplicate_ids),
            ).fetchone()[0]
            if refunded >= len(duplicate_ids):
                conn.rollback()
                return None

        conn.execute(
            """
            INSERT INTO refunds (
                refund_id,
                customer_id,
                transaction_id,
                amount,
                currency,
                reason,
                status,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                refund_id,
                customer_id,
                transaction_id,
                amount,
                currency,
                reason,
                "pending",
                created_at,
            ),
        )

        conn.commit()

        return {
            "refund_id": refund_id,
            "customer_id": customer_id,
            "transaction_id": transaction_id,
            "amount": amount,
            "currency": currency,
            "reason": reason,
            "status": "pending",
            "created_at": created_at,
            "staff_note": None,
        }

    except sqlite3.IntegrityError:
        conn.rollback()
        raise

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


def get_refunds(customer_id):
    conn = get_connection()

    rows = conn.execute(
        """
        SELECT
            refund_id,
            customer_id,
            transaction_id,
            amount,
            currency,
            reason,
            status,
            created_at,
            staff_note
        FROM refunds
        WHERE customer_id = ?
        ORDER BY id DESC
        """,
        (customer_id,),
    ).fetchall()

    conn.close()

    return [dict(row) for row in rows]


def refund_active(customer_id, transaction_id):
    """True when a refund request exists that staff have not rejected."""
    with closing(get_connection()) as conn:
        return conn.execute(
            """SELECT 1 FROM refunds WHERE customer_id = ? AND transaction_id = ?
               AND status != 'rejected' LIMIT 1""",
            (customer_id, transaction_id),
        ).fetchone() is not None


def staff_queue(only_customer=None):
    """Refunds and tickets, newest first. Demo records are only shown to their own visitor."""
    where, values = (
        ("customer_id = ?", (only_customer,)) if only_customer
        else ("customer_id NOT LIKE 'DEMO-%'", ())
    )
    with closing(get_connection()) as conn:
        return {
            name: [dict(row) for row in conn.execute(
                f"SELECT * FROM {table} WHERE {where} ORDER BY id DESC", values)]
            for name, table in (("refunds", "refunds"), ("tickets", "support_tickets"))
        }


def delete_old_demos(before):
    """Remove demo visitors created before an ISO timestamp, with everything they wrote."""
    with closing(get_connection()) as conn, conn:
        old = [row[0] for row in conn.execute(
            "SELECT customer_id FROM users WHERE customer_id LIKE 'DEMO-%' AND created_at < ?", (before,))]
        for table in ("refunds", "support_tickets", "conversations", "users"):
            conn.executemany(f"DELETE FROM {table} WHERE customer_id = ?", [(c,) for c in old])
    return len(old)


def decide(kind, record_id, status, note, staff, only_customer=None):
    """Record one final staff decision. Returns False if it was already decided."""
    table, key, waiting = {
        "refund": ("refunds", "refund_id", "pending"),
        "ticket": ("support_tickets", "ticket_id", "open"),
    }[kind]
    scope, values = (
        ("customer_id = ?", (only_customer,)) if only_customer
        else ("customer_id NOT LIKE 'DEMO-%'", ())
    )
    with closing(get_connection()) as conn, conn:
        # The status check is part of the update, so two agents cannot both decide.
        changed = conn.execute(
            f"""UPDATE {table} SET status = ?, staff_note = ?, decided_by = ?, decided_at = ?
                WHERE {key} = ? AND status = ? AND {scope}""",
            (status, note, staff, datetime.now(timezone.utc).isoformat(), record_id, waiting, *values),
        ).rowcount
        if not changed and not conn.execute(
            f"SELECT 1 FROM {table} WHERE {key} = ? AND {scope}", (record_id, *values)
        ).fetchone():
            raise LookupError(record_id)
    return bool(changed)


def refund_exists(customer_id, transaction_id):
    conn = get_connection()

    try:
        row = conn.execute(
            """
            SELECT refund_id
            FROM refunds
            WHERE customer_id = ?
            AND transaction_id = ?
            LIMIT 1
            """,
            (customer_id, transaction_id),
        ).fetchone()

        return row is not None

    finally:
        conn.close()


def create_ticket(
    ticket_id,
    customer_id,
    issue,
):
    created_at = datetime.now(timezone.utc).isoformat()

    # Commit or roll back before closing so failed inserts release the write lock.
    with closing(get_connection()) as conn, conn:
        conn.execute(
            """
            INSERT INTO support_tickets (ticket_id, customer_id, issue, status, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (ticket_id, customer_id, issue, "open", created_at),
        )

    return {
        "ticket_id": ticket_id,
        "customer_id": customer_id,
        "issue": issue,
        "status": "open",
        "created_at": created_at,
        "staff_note": None,
    }


def _dispute_prefix(transaction_id):
    return f"Transfer dispute {transaction_id}:"


def _find_dispute(conn, customer_id, transaction_id):
    prefix = _dispute_prefix(transaction_id)
    row = conn.execute(
        """SELECT ticket_id, customer_id, issue, status, created_at, staff_note FROM support_tickets
           WHERE customer_id = ? AND substr(issue, 1, ?) = ? LIMIT 1""",
        (customer_id, len(prefix), prefix),
    ).fetchone()
    return dict(row) if row else None


def dispute_ticket(customer_id, transaction_id):
    with closing(get_connection()) as conn:
        return _find_dispute(conn, customer_id, transaction_id)


def create_dispute_ticket(ticket_id, customer_id, transaction_id, details):
    """Create the only dispute for a transfer, or return None if one exists."""
    created_at = datetime.now(timezone.utc).isoformat()
    issue = f"{_dispute_prefix(transaction_id)} {details}"
    with closing(get_connection()) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        if _find_dispute(conn, customer_id, transaction_id):
            return None
        conn.execute(
            """INSERT INTO support_tickets (ticket_id, customer_id, issue, status, created_at)
               VALUES (?, ?, ?, 'open', ?)""",
            (ticket_id, customer_id, issue, created_at),
        )
    return {"ticket_id": ticket_id, "customer_id": customer_id, "issue": issue,
            "status": "open", "created_at": created_at, "staff_note": None}


def get_tickets(customer_id):
    conn = get_connection()

    rows = conn.execute(
        """
        SELECT
            ticket_id,
            customer_id,
            issue,
            status,
            created_at,
            staff_note
        FROM support_tickets
        WHERE customer_id = ?
        ORDER BY id DESC
        """,
        (customer_id,),
    ).fetchall()

    conn.close()

    return [dict(row) for row in rows]
def create_user(email, customer_id, password_hash):
    conn = get_connection()

    user_id = str(uuid.uuid4())
    created_at = datetime.now(timezone.utc).isoformat()

    try:
        conn.execute(
            """
            INSERT INTO users (
                user_id,
                email,
                customer_id,
                password_hash,
                created_at
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                user_id,
                email,
                customer_id,
                password_hash,
                created_at,
            ),
        )

        conn.commit()

        return {
            "user_id": user_id,
            "email": email,
            "customer_id": customer_id,
            "created_at": created_at,
        }

    finally:
        conn.close()


def get_user_by_email(email):
    conn = get_connection()

    try:
        user = conn.execute(
            "SELECT * FROM users WHERE email = ?",
            (email,),
        ).fetchone()

        return dict(user) if user else None

    finally:
        conn.close()


def get_user_by_id(user_id):
    conn = get_connection()

    try:
        user = conn.execute(
            "SELECT * FROM users WHERE user_id = ?",
            (user_id,),
        ).fetchone()

        return dict(user) if user else None

    finally:
        conn.close()


def confirm_policy_review(customer_id, conversation_id, command):
    """Consume the latest offer and save its receipt in one SQLite transaction."""
    with closing(get_connection()) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        rows = conn.execute(
            """SELECT id, role, content, review_for FROM conversations
               WHERE customer_id = ? AND conversation_id = ?
               ORDER BY id DESC LIMIT 2""",
            (customer_id, conversation_id),
        ).fetchall()
        if (len(rows) != 2 or rows[0]["role"] != "assistant"
                or rows[0]["review_for"] != rows[1]["id"]
                or rows[1]["role"] != "user"):
            return None

        ticket_id = f"TICKET-{str(uuid.uuid4()).upper()}"
        now = datetime.now(timezone.utc).isoformat()
        conn.execute(
            """INSERT INTO support_tickets
               (ticket_id, customer_id, issue, status, created_at)
               VALUES (?, ?, ?, 'open', ?)""",
            (ticket_id, customer_id, rows[1]["content"], now),
        )
        receipt = f"Your question was sent for human review. Ticket {ticket_id} (open)."
        conn.executemany(
            """INSERT INTO conversations
               (conversation_id, customer_id, role, content, created_at)
               VALUES (?, ?, ?, ?, ?)""",
            [(conversation_id, customer_id, role, text, now)
             for role, text in (("user", command), ("assistant", receipt))],
        )
        return receipt
