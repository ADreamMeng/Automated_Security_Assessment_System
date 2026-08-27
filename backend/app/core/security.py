from __future__ import annotations

import hashlib
import os
import time

import jwt

from .config import settings

# ── password hashing ───────────────────────────────────────────────
_HASH_ITERATIONS = 100_000
_HASH_LEN = 32


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, _HASH_ITERATIONS, dklen=_HASH_LEN)
    return salt.hex() + ":" + dk.hex()


def verify_password(password: str, password_hash: str) -> bool:
    try:
        salt_hex, dk_hex = password_hash.split(":")
        salt = bytes.fromhex(salt_hex)
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, _HASH_ITERATIONS, dklen=_HASH_LEN)
        return dk.hex() == dk_hex
    except Exception:
        return False


# ── JWT ────────────────────────────────────────────────────────────
_ALGORITHM = "HS256"
_TOKEN_EXPIRE = 86400  # 24h


def create_access_token(user_id: int, role: str) -> str:
    payload = {
        "sub": str(user_id),
        "role": role,
        "exp": int(time.time()) + _TOKEN_EXPIRE,
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=_ALGORITHM)


def decode_access_token(token: str) -> dict | None:
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[_ALGORITHM])
        return payload
    except jwt.PyJWTError:
        return None
