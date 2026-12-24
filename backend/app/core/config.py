import os

SECRET_KEY = os.getenv("SECRET_KEY")

if not SECRET_KEY:
    raise RuntimeError(
        "SECRET_KEY environment variable has not been configured."
    )

if len(SECRET_KEY) < 32:
    raise RuntimeError(
        "SECRET_KEY must contain at least 32 characters."
    )

ALGORITHM = "HS256"

ACCESS_TOKEN_EXPIRE_MINUTES = 30

# Public "Try the demo" button. Set DEMO_ENABLED=false to switch it off.
DEMO_ENABLED = os.getenv("DEMO_ENABLED", "true").strip().lower() != "false"
DEMO_MINUTES = 120
# These protect the shared Gemini quota from one visitor or a busy day.
DEMO_MESSAGES_PER_VISITOR = 30
DEMO_MESSAGES_PER_DAY = 200

# One staff sign-in. The staff page stays switched off until both are set.
STAFF_EMAIL = os.getenv("STAFF_EMAIL", "").strip().lower()
STAFF_PASSWORD = os.getenv("STAFF_PASSWORD", "")

if STAFF_PASSWORD and len(STAFF_PASSWORD) < 12:
    raise RuntimeError(
        "STAFF_PASSWORD must contain at least 12 characters."
    )