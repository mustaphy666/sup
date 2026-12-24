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

# One staff sign-in. The staff page stays switched off until both are set.
STAFF_EMAIL = os.getenv("STAFF_EMAIL", "").strip().lower()
STAFF_PASSWORD = os.getenv("STAFF_PASSWORD", "")

if STAFF_PASSWORD and len(STAFF_PASSWORD) < 12:
    raise RuntimeError(
        "STAFF_PASSWORD must contain at least 12 characters."
    )