# backend/src/jd_ingestion/auth/security.py

from passlib.context import CryptContext

# Password hashing configuration
# Configure bcrypt with compatibility for bcrypt 5.x
pwd_context = CryptContext(
    schemes=["bcrypt"],
    deprecated="auto",
    bcrypt__ident="2b",  # Use bcrypt $2b$ variant
    bcrypt__min_rounds=12,  # Set reasonable cost factor
)
