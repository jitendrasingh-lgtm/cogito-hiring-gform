import os
import hashlib
import secrets
from datetime import datetime, timedelta
from typing import Optional, Tuple

from jose import JWTError, jwt
from fastapi import Request
from fastapi.responses import RedirectResponse
from dotenv import load_dotenv

load_dotenv()

_secret_default = "cogito-change-me-in-production-use-32-chars-min"
SECRET   = os.getenv("JWT_SECRET", _secret_default)
ALGO     = "HS256"
EXPIRE_H = 8
COOKIE   = "cogito_token"

# Kept for backward-compat seeding on first startup
HR_USER = os.getenv("HR_USERNAME") or ""
HR_PASS = os.getenv("HR_PASSWORD") or ""

if SECRET == _secret_default:
    import warnings
    warnings.warn("JWT_SECRET is using the insecure default. Set JWT_SECRET in your .env file.", stacklevel=2)


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100_000)
    return f"{salt}:{dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt, dk_hex = stored_hash.split(":", 1)
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100_000)
        return dk.hex() == dk_hex
    except Exception:
        return False


def make_token(username: str, role: str = "hr") -> str:
    exp = datetime.utcnow() + timedelta(hours=EXPIRE_H)
    return jwt.encode({"sub": username, "role": role, "exp": exp}, SECRET, algorithm=ALGO)


def decode_token(token: str) -> Optional[dict]:
    try:
        payload = jwt.decode(token, SECRET, algorithms=[ALGO])
        return {"username": payload.get("sub"), "role": payload.get("role", "hr")}
    except JWTError:
        return None


def get_user_info(request: Request) -> Optional[dict]:
    """Return {"username": str, "role": str} or None."""
    token = request.cookies.get(COOKIE)
    return decode_token(token) if token else None


def get_user(request: Request) -> Optional[str]:
    info = get_user_info(request)
    return info["username"] if info else None


def check_auth(request: Request) -> Tuple[Optional[str], Optional[RedirectResponse]]:
    """Require any authenticated user. Returns (username, None) or (None, redirect)."""
    info = get_user_info(request)
    if not info:
        return None, RedirectResponse("/login", status_code=302)
    return info["username"], None


def check_admin(request: Request) -> Tuple[Optional[dict], Optional[RedirectResponse]]:
    """Require admin role. Returns (user_info_dict, None) or (None, redirect)."""
    info = get_user_info(request)
    if not info:
        return None, RedirectResponse("/login", status_code=302)
    if info.get("role") != "admin":
        return None, RedirectResponse("/hr", status_code=302)
    return info, None
