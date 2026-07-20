"""Password hashing utilities (bcrypt via passlib)."""
from passlib.context import CryptContext

_pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(raw: str) -> str:
    """Return bcrypt hash of raw password."""
    return _pwd_context.hash(raw)


def verify_password(raw: str, hashed: str) -> bool:
    """Verify raw password matches hashed."""
    try:
        return _pwd_context.verify(raw, hashed)
    except (ValueError, TypeError):
        return False
