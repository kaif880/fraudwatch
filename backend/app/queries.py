"""All SQL in one place. Every value is a bound parameter."""

EVENT_COLUMNS = """id, external_id, source, batch_id, amount, risk_score, is_anomaly,
    risk_level, unusual_features, model_version, created_at, acknowledged_at"""

INSERT_EVENTS = f"""
INSERT INTO events (external_id, source, batch_id, amount, features, risk_score,
                    is_anomaly, risk_level, unusual_features, model_version, created_by)
SELECT r.external_id, r.source, r.batch_id, r.amount, r.features, r.risk_score,
       r.is_anomaly, r.risk_level, r.unusual_features, r.model_version, %(user_id)s
FROM jsonb_to_recordset(%(rows)s::jsonb) AS r(
    external_id text, source text, batch_id uuid, amount double precision, features jsonb,
    risk_score double precision, is_anomaly boolean, risk_level text,
    unusual_features jsonb, model_version text)
ON CONFLICT (created_by, external_id) DO NOTHING
RETURNING {EVENT_COLUMNS}
"""

EVENT_BY_EXTERNAL_ID = f"""
SELECT {EVENT_COLUMNS}, features FROM events
WHERE created_by = %(user_id)s AND external_id = %(external_id)s
"""

RECENT_EVENTS = f"SELECT {EVENT_COLUMNS} FROM events ORDER BY created_at DESC, id DESC LIMIT %(limit)s"

ALERTS = f"""
SELECT {EVENT_COLUMNS} FROM events
WHERE is_anomaly AND (%(include_acknowledged)s::boolean OR acknowledged_at IS NULL)
ORDER BY created_at DESC, id DESC LIMIT %(limit)s
"""

ACKNOWLEDGE = f"""
UPDATE events SET acknowledged_at = now(), acknowledged_by = %(user_id)s
WHERE id = %(id)s AND is_anomaly AND acknowledged_at IS NULL
RETURNING {EVENT_COLUMNS}
"""

# Current window and the equally long window before it.
SUMMARY = """
WITH w AS (SELECT make_interval(mins => %(minutes)s::int) AS span)
SELECT
  count(*) FILTER (WHERE created_at >= now() - span)                    AS total,
  count(*) FILTER (WHERE created_at >= now() - span AND is_anomaly)     AS anomalies,
  avg(risk_score) FILTER (WHERE created_at >= now() - span)             AS avg_risk,
  count(*) FILTER (WHERE created_at < now() - span)                     AS previous_total,
  count(*) FILTER (WHERE created_at < now() - span AND is_anomaly)      AS previous_anomalies,
  coalesce(sum(amount) FILTER (WHERE created_at >= now() - span AND is_anomaly), 0)
                                                                        AS flagged_amount
FROM events, w
WHERE created_at >= now() - 2 * span
"""

OPEN_ALERTS = "SELECT count(*) AS open_alerts FROM events WHERE is_anomaly AND acknowledged_at IS NULL"

LEVELS = """
SELECT risk_level, count(*) AS count FROM events
WHERE created_at >= now() - make_interval(mins => %(minutes)s::int)
GROUP BY risk_level
"""

TOP_UNUSUAL = """
SELECT f ->> 'feature' AS feature, count(*) AS count
FROM events, jsonb_array_elements(unusual_features) AS f
WHERE is_anomaly AND created_at >= now() - make_interval(mins => %(minutes)s::int)
GROUP BY 1 ORDER BY 2 DESC, 1 LIMIT 5
"""

# Empty buckets are returned too, with NULL risk, so charts show real gaps.
TIMESERIES = """
WITH p AS (
  SELECT make_interval(secs => %(bucket_seconds)s::int) AS step,
         now() - make_interval(mins => %(minutes)s::int) AS since
), edges AS (
  SELECT step,
         date_bin(step, since, TIMESTAMPTZ '2000-01-01+00') AS first,
         date_bin(step, now(), TIMESTAMPTZ '2000-01-01+00') AS last
  FROM p
), agg AS (
  SELECT date_bin(e.step, ev.created_at, TIMESTAMPTZ '2000-01-01+00') AS bucket,
         count(*) AS total,
         count(*) FILTER (WHERE ev.is_anomaly) AS anomalies,
         avg(ev.risk_score) AS avg_risk,
         max(ev.risk_score) AS max_risk
  FROM events ev JOIN edges e ON ev.created_at >= e.first
  GROUP BY 1
)
SELECT g.bucket, coalesce(a.total, 0) AS total, coalesce(a.anomalies, 0) AS anomalies,
       a.avg_risk, a.max_risk
FROM edges e
CROSS JOIN LATERAL generate_series(e.first, e.last, e.step) AS g(bucket)
LEFT JOIN agg a ON a.bucket = g.bucket
ORDER BY g.bucket
"""
