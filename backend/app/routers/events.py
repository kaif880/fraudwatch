import uuid

from fastapi import APIRouter, HTTPException, Query, Request, Response, UploadFile

from .. import queries
from ..csv_ingest import CsvError, parse_csv
from ..deps import Sender, Viewer, enforce_limit
from ..schemas import EventIn
from ..service import announce, score_and_store

router = APIRouter(prefix="/api", tags=["events"])


@router.post("/events", status_code=201)
def create_event(body: EventIn, request: Request, response: Response, user: Sender):
    state = request.app.state
    enforce_limit(request, f"ingest:{user['id']}", state.settings.ingest_per_minute, fail_closed=True)
    inserted = score_and_store(state.pool, state.scorer, [(body.event_id, body.features)], "api", user["id"])
    if inserted:
        announce(state.redis, 1, int(inserted[0]["is_anomaly"]))
        return {**inserted[0], "duplicate": False}
    with state.pool.connection() as conn:
        existing = conn.execute(
            queries.EVENT_BY_EXTERNAL_ID, {"user_id": user["id"], "external_id": body.event_id}
        ).fetchone()
    if existing is None or existing.pop("features") != body.features:
        raise HTTPException(409, "event_id was already used with different data")
    response.status_code = 200
    return {**existing, "duplicate": True}


@router.post("/events/upload", status_code=201)
def upload_csv(file: UploadFile, request: Request, user: Sender):
    state = request.app.state
    enforce_limit(request, f"upload:{user['id']}", state.settings.upload_per_minute, fail_closed=True)
    try:
        parsed = parse_csv(file.file.read(), state.settings.max_csv_rows)
    except CsvError as exc:
        raise HTTPException(422, str(exc)) from None
    batch_id = uuid.uuid4()
    inserted = score_and_store(state.pool, state.scorer, parsed.rows, "csv", user["id"], batch_id)
    anomalies = sum(r["is_anomaly"] for r in inserted)
    if inserted:
        announce(state.redis, len(inserted), anomalies)
    return {
        "batch_id": batch_id,
        "inserted": len(inserted),
        "anomalies": anomalies,
        "duplicates": len(parsed.rows) - len(inserted),
        "rejected": parsed.rejected,
        "errors": parsed.errors,
    }


@router.get("/events")
def recent_events(request: Request, _: Viewer, limit: int = Query(50, ge=1, le=500)):
    with request.app.state.pool.connection() as conn:
        return conn.execute(queries.RECENT_EVENTS, {"limit": limit}).fetchall()


@router.get("/alerts")
def alerts(request: Request, _: Viewer, include_acknowledged: bool = False,
           limit: int = Query(50, ge=1, le=500)):
    with request.app.state.pool.connection() as conn:
        return conn.execute(
            queries.ALERTS, {"include_acknowledged": include_acknowledged, "limit": limit}
        ).fetchall()


@router.post("/alerts/{alert_id}/ack")
def acknowledge(alert_id: int, request: Request, user: Viewer):
    state = request.app.state
    with state.pool.connection() as conn:
        row = conn.execute(queries.ACKNOWLEDGE, {"id": alert_id, "user_id": user["id"]}).fetchone()
    if row is None:
        raise HTTPException(404, "no open alert with this id")
    announce(state.redis, 0, 0)
    return row
