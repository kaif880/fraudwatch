import asyncio
import json
import logging
import time

from fastapi import APIRouter, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import StreamingResponse
from redis import RedisError
from redis import asyncio as aioredis

from .. import queries
from ..deps import Viewer
from ..insights import build_insights, rate
from ..service import CHANNEL, VERSION_KEY

router = APIRouter(prefix="/api", tags=["stats"])
log = logging.getLogger(__name__)
CACHE_SECONDS = 5


@router.get("/stats")
def stats(request: Request, _: Viewer, minutes: int = Query(60, ge=5, le=10_080)):
    state = request.app.state
    key = None
    try:
        version = state.redis.get(VERSION_KEY) or "0"
        key = f"fraudwatch:stats:{minutes}:{version}"
        if cached := state.redis.get(key):
            return json.loads(cached)
    except RedisError:
        log.warning("stats cache unavailable", exc_info=True)

    bucket_seconds = max(60, (minutes * 60) // 60)  # about 60 points per chart
    params = {"minutes": minutes, "bucket_seconds": bucket_seconds}
    with state.pool.connection() as conn:
        summary = conn.execute(queries.SUMMARY, params).fetchone()
        open_alerts = conn.execute(queries.OPEN_ALERTS).fetchone()["open_alerts"]
        levels = conn.execute(queries.LEVELS, params).fetchall()
        top = conn.execute(queries.TOP_UNUSUAL, params).fetchall()
        series = conn.execute(queries.TIMESERIES, params).fetchall()

    scorer = state.scorer
    payload = jsonable_encoder({
        "summary": {**summary, "anomaly_rate": rate(summary["anomalies"], summary["total"]),
                    "open_alerts": open_alerts},
        "levels": {r["risk_level"]: r["count"] for r in levels},
        "insights": build_insights(summary, top),
        "timeseries": series,
        "bucket_seconds": bucket_seconds,
        "model": {"version": scorer.version, "synthetic": scorer.synthetic,
                  "threshold": scorer.threshold, "metrics": scorer.metrics},
    })
    if key:
        try:
            state.redis.setex(key, CACHE_SECONDS, json.dumps(payload))
        except RedisError:
            log.warning("stats cache unavailable", exc_info=True)
    return payload


@router.get("/stream")
async def stream(request: Request, user: Viewer):
    """Server-sent events. Messages only say "data changed"; the client then refetches."""
    url = request.app.state.settings.redis_url
    expires = user["token_expires"]

    async def messages():
        client = aioredis.from_url(url, decode_responses=True)
        pubsub = client.pubsub()
        try:
            await pubsub.subscribe(CHANNEL)
            yield ": connected\n\n"
            last_sent = time.monotonic()
            while time.time() < expires and not await request.is_disconnected():
                message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                if message:
                    yield f"event: update\ndata: {message['data']}\n\n"
                    last_sent = time.monotonic()
                elif time.monotonic() - last_sent > 15:
                    yield ": keepalive\n\n"
                    last_sent = time.monotonic()
                else:
                    await asyncio.sleep(0.05)
        finally:
            await pubsub.aclose()
            await client.aclose()

    return StreamingResponse(messages(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
