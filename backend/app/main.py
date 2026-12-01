from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from redis import Redis

from .body_limit import BodyLimitMiddleware
from .config import Settings
from .db import init_schema, make_pool
from .routers import auth, events, stats
from .scoring import Scorer
from .security import hash_password


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        settings.check()
        app.state.settings = settings
        app.state.scorer = Scorer.load(settings.model_path)  # fail fast if there is no model
        app.state.pool = make_pool(settings.database_url)
        app.state.redis = Redis.from_url(settings.redis_url, decode_responses=True,
                                         socket_timeout=2, socket_connect_timeout=2)
        init_schema(app.state.pool)
        if settings.admin_username and settings.admin_password:
            # Creates the first admin only; never overwrites an existing password.
            with app.state.pool.connection() as conn:
                conn.execute(
                    "INSERT INTO users (username, password_hash, role) VALUES (%s, %s, 'admin') "
                    "ON CONFLICT (username) DO NOTHING",
                    (settings.admin_username, hash_password(settings.admin_password)),
                )
        yield
        app.state.pool.close()
        app.state.redis.close()

    app = FastAPI(title="FraudWatch API", lifespan=lifespan)
    app.add_middleware(BodyLimitMiddleware, max_bytes=settings.max_upload_bytes)
    # Added last so it is outermost and CORS headers are present on 413 responses too.
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins,
                       allow_methods=["GET", "POST"], allow_headers=["Authorization", "Content-Type"])

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError):
        # Do not echo the input back: it may contain passwords, or NaN which breaks JSON.
        errors = [{"loc": e["loc"], "msg": e["msg"]} for e in exc.errors()]
        return JSONResponse({"detail": jsonable_encoder(errors)}, status_code=422)

    app.include_router(auth.router)
    app.include_router(events.router)
    app.include_router(stats.router)

    @app.get("/health")
    def health(request: Request):
        try:
            with request.app.state.pool.connection(timeout=3) as conn:
                conn.execute("SELECT 1")
            request.app.state.redis.ping()
        except Exception:
            raise HTTPException(503, "dependency unavailable") from None
        return {"status": "ok"}

    return app


app = create_app()
