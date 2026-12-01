# FraudWatch

Real-time transaction risk scoring. A live event or a CSV goes to FastAPI; a model returns a
0–100 risk score and a Normal/Anomaly flag; results are stored in PostgreSQL; a Next.js
dashboard updates live.

```
client / system ──JWT──> FastAPI ──> model (XGBoost)
                            ├──> PostgreSQL (events, alerts, users)
                            └──> Redis (rate limit, stats cache, pub/sub) ──SSE──> dashboard
```

## Results on the Kaggle data

From one local training run (XGBoost, time-based split, newest 20% as the test set:
56,962 transactions, 75 of them fraud).

| Metric | Value |
|---|---|
| Frauds caught | 55 of 75 |
| False alarms | 5 |
| Recall | 73.3% |
| Precision | 91.7% |
| PR-AUC | 0.80 |

Precision and recall are calculated from the confusion-matrix counts of that run. Results can differ
with other library versions or settings.

## Windows (PowerShell)

In step 1 of the quick start, use `copy .env.example .env`, then `notepad .env`.
To generate a random value for `JWT_SECRET`: `[guid]::NewGuid().ToString("N")`.

## Quick start

1. `cp .env.example .env` and fill the three empty values (`openssl rand -hex 32`).
2. Data: download `creditcard.csv` from
   [Kaggle: Credit Card Fraud Detection](https://www.kaggle.com/datasets/mlg-ulb/creditcardfraud)
   into `data/`. Check the licence on that page. For a quick demo without it, set `ALLOW_SYNTHETIC=1`.
3. `docker compose up --build`
4. Dashboard: http://localhost:3000 (sign in with `ADMIN_USERNAME` / `ADMIN_PASSWORD`).
   API docs: http://localhost:8000/docs
5. Live traffic:
   `FW_USER=admin FW_PASSWORD=... python3 scripts/simulate.py data/sample_synthetic.csv --rate 3`

`sample_synthetic.csv` is made-up data. With a model trained on the Kaggle file, replay or upload
a slice of that file instead, because synthetic rows do not resemble it. For example:
`(head -n 1 data/creditcard.csv; tail -n 5000 data/creditcard.csv) > /tmp/slice.csv`
(this slice is from the newest 20%, which training holds out as the test set).

To retrain: `docker compose down`, then `docker volume rm <project>_models` (see `docker volume ls`),
then start again. The database is kept.

## API

| Method | Path | Roles | Purpose |
|---|---|---|---|
| POST | `/api/auth/login` | public | get a JWT |
| GET | `/api/auth/me` | any | current user |
| POST | `/api/auth/users` | admin | create a user |
| POST | `/api/events` | any | score one event; `event_id` makes retries safe |
| POST | `/api/events/upload` | any | score a CSV (multipart field `file`) |
| GET | `/api/events` | admin, analyst | latest events |
| GET | `/api/alerts` | admin, analyst | open anomalies |
| POST | `/api/alerts/{id}/ack` | admin, analyst | acknowledge |
| GET | `/api/stats?minutes=60` | admin, analyst | KPIs, trends, insights, model info |
| GET | `/api/stream` | admin, analyst | server-sent update notices |

Give machine clients the `ingestor` role: it can send events but cannot read stored data.

Event body: `{"event_id": "optional", "features": {"V1": 0.1, "...": 0, "V28": 0, "Amount": 49.9}}`
(all 29 features are required).

## Model

- Features: V1–V28 and Amount. `Time` is only used to split the data.
- Split by time: oldest 60% train, next 20% to pick the threshold (best F2), newest 20% test.
- XGBoost; `--model sklearn` uses HistGradientBoosting instead.
- Fraud is very rare, so judge it by PR-AUC, precision and recall, not accuracy.
  Results are written to `model.metrics.json`.
- `risk_score` is model output × 100. It is not a calibrated probability.
- "Unusual inputs" lists features far from normal training traffic. It is not SHAP and does not
  explain the model's decision.
- V1–V28 are anonymised PCA components in the Kaggle data. A real payment system would need its own
  feature pipeline and a model trained on its own data.

## Tests

```
cd backend && pip install -r requirements-dev.txt
pytest                      # core tests
TEST_DATABASE_URL=postgresql://... TEST_REDIS_URL=redis://localhost:6379/15 pytest   # plus API tests
```
**The API tests delete data. Use only a throwaway database and Redis index.**

## Before production

- Add TLS and a reverse proxy. The login limit is per client IP; behind a proxy or Docker NAT,
  configure trusted forwarded headers, or all clients may share one limit.
- Move the JWT from `sessionStorage` to an httpOnly cookie (with CSRF protection); add token revocation.
- If Redis is down, login is refused and ingest runs without a rate limit.
- CSV scoring happens inside the request. For large files use a job queue.
- Use schema migrations (Alembic), data retention, and model drift monitoring.
- Commit `package-lock.json` and pin Python versions for repeatable builds.
- Load only model files you trained yourself (`joblib` can execute code).
