#!/usr/bin/env python3
"""Replay CSV rows to the API one at a time, like a live system. Standard library only.

    FW_USER=admin FW_PASSWORD=... python scripts/simulate.py data/sample_synthetic.csv --rate 3
"""
import argparse
import csv
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid

FEATURES = [f"V{i}" for i in range(1, 29)] + ["Amount"]


def post(url: str, body: dict, token: str | None = None) -> dict:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, json.dumps(body).encode(), headers)
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.load(response)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("csv_file")
    parser.add_argument("--api", default="http://localhost:8000")
    parser.add_argument("--rate", type=float, default=2.0, help="events per second")
    args = parser.parse_args()
    if args.rate <= 0:
        parser.error("--rate must be positive")
    try:
        credentials = {"username": os.environ["FW_USER"], "password": os.environ["FW_PASSWORD"]}
    except KeyError:
        sys.exit("Set FW_USER and FW_PASSWORD")

    def login() -> str:
        return post(f"{args.api}/api/auth/login", credentials)["access_token"]

    token = login()
    run = uuid.uuid4().hex[:8]
    with open(args.csv_file, newline="") as handle:
        for number, row in enumerate(csv.DictReader(handle), start=1):
            body = {"event_id": f"sim-{run}-{number}",
                    "features": {f: float(row[f]) for f in FEATURES}}
            while True:
                try:
                    result = post(f"{args.api}/api/events", body, token)
                    break
                except urllib.error.HTTPError as error:
                    if error.code == 401:
                        token = login()
                    elif error.code == 429:
                        time.sleep(int(error.headers.get("Retry-After", 5)))
                    else:
                        sys.exit(f"HTTP {error.code}: {error.read().decode()[:300]}")
            flag = "ANOMALY" if result["is_anomaly"] else "normal"
            print(f"{number:6d}  risk={result['risk_score']:6.2f}  {flag}")
            time.sleep(1 / args.rate)


if __name__ == "__main__":
    main()
