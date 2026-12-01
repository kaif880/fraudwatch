"""Password hashing (scrypt, standard library) and JWT handling."""
import hashlib
import hmac
import secrets
import time

import jwt

ALGORITHM = "HS256"
ISSUER = "fraudwatch"
_N, _R, _P = 2**14, 8, 1


def _scrypt(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"scrypt${salt.hex()}${_scrypt(password, salt).hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, salt, digest = stored.split("$")
        if scheme != "scrypt":
            return False
        return hmac.compare_digest(_scrypt(password, bytes.fromhex(salt)), bytes.fromhex(digest))
    except ValueError:
        return False


# Verified against when the username does not exist, so timing does not reveal it.
DUMMY_HASH = hash_password(secrets.token_hex(16))


def create_token(user_id: int, secret: str, minutes: int) -> str:
    now = int(time.time())
    claims = {"sub": str(user_id), "iss": ISSUER, "iat": now, "exp": now + minutes * 60}
    return jwt.encode(claims, secret, algorithm=ALGORITHM)


def decode_token(token: str, secret: str) -> dict:
    """Raise jwt.InvalidTokenError when the token is bad or expired."""
    return jwt.decode(
        token, secret, algorithms=[ALGORITHM], issuer=ISSUER,
        options={"require": ["sub", "iss", "iat", "exp"]},
    )
