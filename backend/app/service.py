"""Score rows, store them, and announce the change."""
import json
import logging

from redis import RedisError

from . import queries
from .scoring import Scorer

CHANNEL = "fraudwatch:events"
VERSION_KEY = "fraudwatch:data-version"
CHUNK = 1000
log = logging.getLogger(__name__)


def score_and_store(pool, scorer: Scorer, rows, source: str, user_id: int, batch_id=None) -> list[dict]:
    """rows: list of (external_id | None, features). All chunks share one transaction."""
    inserted: list[dict] = []
    with pool.connection() as conn:
        for start in range(0, len(rows), CHUNK):
            chunk = rows[start:start + CHUNK]
            scores = scorer.score_many([features for _, features in chunk])
            records = [
                {
                    "external_id": external_id, "source": source,
                    "batch_id": str(batch_id) if batch_id else None,
                    "amount": features["Amount"], "features": features,
                    "risk_score": s.risk_score, "is_anomaly": s.is_anomaly,
                    "risk_level": s.risk_level, "unusual_features": s.unusual_features,
                    "model_version": scorer.version,
                }
                for (external_id, features), s in zip(chunk, scores)
            ]
            cursor = conn.execute(queries.INSERT_EVENTS, {"user_id": user_id, "rows": json.dumps(records)})
            inserted.extend(cursor.fetchall())
    return inserted


def announce(redis_client, inserted: int, anomalies: int) -> None:
    """Best effort: the data is already committed, so a Redis error must not fail the request."""
    try:
        redis_client.incr(VERSION_KEY)
        redis_client.publish(CHANNEL, json.dumps({"inserted": inserted, "anomalies": anomalies}))
    except RedisError:
        log.warning("could not publish update", exc_info=True)
