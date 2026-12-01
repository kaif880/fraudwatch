import asyncio
import time

import jwt
import pytest

from app.body_limit import BodyLimitMiddleware
from app.config import Settings
from app.csv_ingest import CsvError, parse_csv
from app.features import FEATURES, validate_features
from app.insights import build_insights
from app.security import create_token, decode_token, hash_password, verify_password
from ml.synthetic import make_synthetic
from ml.train import time_split

SECRET = "x" * 40


def row(**overrides):
    return {**{f: 0.0 for f in FEATURES}, "Amount": 10.0, **overrides}


def to_csv(rows, columns=FEATURES):
    lines = [",".join(columns)] + [",".join(str(r.get(c, "")) for c in columns) for r in rows]
    return "\n".join(lines).encode()


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), "abc", None, True, -1, 10**400])
def test_bad_amount_rejected(bad):
    with pytest.raises(ValueError):
        validate_features(row(Amount=bad))


def test_missing_and_unknown_features_rejected():
    incomplete = row()
    del incomplete["V7"]
    with pytest.raises(ValueError, match="V7"):
        validate_features(incomplete)
    with pytest.raises(ValueError, match="unknown"):
        validate_features(row(extra=1))


def test_model_separates_synthetic_classes(scorer):
    data = make_synthetic(n=2000, seed=7)
    scores = scorer.score_many(data[FEATURES].to_dict("records"))
    assert all(0 <= s.risk_score <= 100 for s in scores)
    flagged = [s.is_anomaly for s in scores]
    fraud_rate = sum(f for f, y in zip(flagged, data["Class"]) if y) / data["Class"].sum()
    false_alarm_rate = sum(f for f, y in zip(flagged, data["Class"]) if not y) / (data["Class"] == 0).sum()
    assert fraud_rate > 0.7 and false_alarm_rate < 0.05


def test_levels_agree_with_flag(scorer):
    for p in [0, scorer.threshold / 2, scorer.threshold - 1e-9, scorer.threshold, 0.95, 1]:
        assert (scorer.level(p) in ("high", "critical")) == (p >= scorer.threshold)


def test_unusual_features_points_at_outlier(scorer):
    result = scorer.score_many([row(V5=50.0)])[0]
    assert result.unusual_features[0]["feature"] == "V5"


def test_time_split_never_leaks_future():
    train_set, validation, test = time_split(make_synthetic(n=6000))
    assert train_set["Time"].max() <= validation["Time"].min()
    assert validation["Time"].max() <= test["Time"].min()


def test_csv_good_bad_rows_and_extra_columns():
    columns = ["event_id", "Time", *FEATURES, "Class"]
    parsed = parse_csv(to_csv([row(event_id="a"), row(V1="oops")], columns), max_rows=10)
    assert [r[0] for r in parsed.rows] == ["a"]
    assert parsed.rejected == 1 and parsed.errors[0]["row"] == 2


@pytest.mark.parametrize("data", [b"", b"a,b\n1,2", ",".join(FEATURES).encode(), b"\xff\xfe\x00"])
def test_csv_unusable_file(data):
    with pytest.raises(CsvError):
        parse_csv(data, max_rows=10)


def test_csv_row_limit_and_extra_values():
    with pytest.raises(CsvError, match="too many"):
        parse_csv(to_csv([row()] * 3), max_rows=2)
    parsed = parse_csv(to_csv([row()]) + b",99", max_rows=5)
    assert parsed.rejected == 1


def test_password_hashing():
    stored = hash_password("correct horse battery")
    assert verify_password("correct horse battery", stored)
    assert not verify_password("wrong", stored)
    assert not verify_password("x", "garbage")


def test_jwt_rejects_tampering_expiry_and_alg_none():
    assert decode_token(create_token(5, SECRET, 1), SECRET)["sub"] == "5"
    with pytest.raises(jwt.InvalidTokenError):
        decode_token(create_token(5, SECRET, 1), "y" * 40)
    with pytest.raises(jwt.ExpiredSignatureError):
        decode_token(create_token(5, SECRET, -1), SECRET)
    unsigned = jwt.encode({"sub": "5", "iss": "fraudwatch", "iat": 0, "exp": int(time.time()) + 60},
                          None, algorithm="none")
    with pytest.raises(jwt.InvalidTokenError):
        decode_token(unsigned, SECRET)


def test_weak_secret_refused():
    with pytest.raises(RuntimeError):
        Settings(database_url="postgresql://x", jwt_secret="short").check()


def test_spike_insight_needs_a_real_increase():
    base = {"total": 100, "anomalies": 10, "previous_total": 100, "previous_anomalies": 2}
    assert build_insights(base, [])[0]["severity"] == "critical"
    assert build_insights({**base, "previous_anomalies": 9}, []) == []


def run_limit(chunks, limit, headers=()):
    seen, sent = [], []

    async def app(scope, receive, send):
        seen.append((await receive())["body"])
        await send({"type": "http.response.start", "status": 200, "headers": []})

    messages = [{"type": "http.request", "body": c, "more_body": i < len(chunks) - 1}
                for i, c in enumerate(chunks)]

    async def receive():
        return messages.pop(0)

    async def send(message):
        sent.append(message)

    asyncio.run(BodyLimitMiddleware(app, limit)({"type": "http", "headers": list(headers)}, receive, send))
    return sent[0]["status"], seen


def test_body_limit():
    assert run_limit([b"ab", b"cd"], 4) == (200, [b"abcd"])
    assert run_limit([b"abc", b"de"], 4) == (413, [])
    assert run_limit([b""], 4, [(b"content-length", b"99")]) == (413, [])
