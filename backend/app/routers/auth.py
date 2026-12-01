from fastapi import APIRouter, HTTPException, Request
from psycopg.errors import UniqueViolation

from ..deps import Admin, Sender, enforce_limit
from ..schemas import LoginIn, UserIn
from ..security import DUMMY_HASH, create_token, hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login")
def login(body: LoginIn, request: Request):
    settings = request.app.state.settings
    # Keyed by client address only: keying on username would let anyone lock out a user.
    client = request.client.host if request.client else "unknown"
    enforce_limit(request, f"login:{client}", settings.login_per_minute, fail_closed=True)
    with request.app.state.pool.connection() as conn:
        user = conn.execute(
            "SELECT id, password_hash, role FROM users WHERE username = %s", (body.username,)
        ).fetchone()
    valid = verify_password(body.password, user["password_hash"] if user else DUMMY_HASH)
    if not user or not valid:
        raise HTTPException(401, "wrong username or password")
    return {
        "access_token": create_token(user["id"], settings.jwt_secret, settings.jwt_minutes),
        "token_type": "bearer",
        "role": user["role"],
    }


@router.get("/me")
def me(user: Sender):
    return {"username": user["username"], "role": user["role"]}


@router.post("/users", status_code=201)
def create_user(body: UserIn, request: Request, _: Admin):
    try:
        with request.app.state.pool.connection() as conn:
            return conn.execute(
                "INSERT INTO users (username, password_hash, role) VALUES (%s, %s, %s) "
                "RETURNING id, username, role",
                (body.username, hash_password(body.password), body.role),
            ).fetchone()
    except UniqueViolation:
        raise HTTPException(409, "username already exists") from None
