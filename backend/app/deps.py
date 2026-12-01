import logging
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis import RedisError

from .ratelimit import hit
from .security import decode_token

bearer = HTTPBearer(auto_error=False)
log = logging.getLogger(__name__)


def current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> dict:
    unauthorized = HTTPException(401, "invalid or missing token", headers={"WWW-Authenticate": "Bearer"})
    if credentials is None:
        raise unauthorized
    try:
        claims = decode_token(credentials.credentials, request.app.state.settings.jwt_secret)
        user_id = int(claims["sub"])
    except (jwt.InvalidTokenError, ValueError):
        raise unauthorized from None
    # Read the role from the database so deleted users lose access immediately.
    with request.app.state.pool.connection() as conn:
        user = conn.execute("SELECT id, username, role FROM users WHERE id = %s", (user_id,)).fetchone()
    if user is None:
        raise unauthorized
    return {**user, "token_expires": claims["exp"]}


def require(*roles: str):
    def check(user: Annotated[dict, Depends(current_user)]) -> dict:
        if user["role"] not in roles:
            raise HTTPException(403, "your role cannot do this")
        return user

    return check


Viewer = Annotated[dict, Depends(require("admin", "analyst"))]
Sender = Annotated[dict, Depends(require("admin", "analyst", "ingestor"))]
Admin = Annotated[dict, Depends(require("admin"))]


def enforce_limit(request: Request, key: str, limit: int, fail_closed: bool = False) -> None:
    try:
        allowed, retry_after = hit(request.app.state.redis, key, limit)
    except RedisError:
        log.warning("rate limiter unavailable", exc_info=True)
        if fail_closed:
            raise HTTPException(503, "temporarily unavailable") from None
        return
    if not allowed:
        raise HTTPException(429, "rate limit exceeded", headers={"Retry-After": str(retry_after)})
