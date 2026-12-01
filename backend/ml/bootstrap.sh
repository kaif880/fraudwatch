#!/bin/sh
# Runs once before the API starts. Real data always replaces a synthetic model.
set -eu
MODEL=/models/model.joblib
REPORT=/models/model.metrics.json

if [ -f /data/creditcard.csv ]; then
    if [ ! -f "$MODEL" ] || grep -q '"synthetic": true' "$REPORT" 2>/dev/null; then
        exec python -m ml.train --data /data/creditcard.csv --out "$MODEL"
    fi
    echo "Model trained on real data already exists. Delete the 'models' volume to retrain."
elif [ -f "$MODEL" ]; then
    echo "Using the existing model."
elif [ "${ALLOW_SYNTHETIC:-0}" = "1" ]; then
    exec python -m ml.train --synthetic --out "$MODEL"
else
    echo "Put creditcard.csv in ./data, or set ALLOW_SYNTHETIC=1 in .env for a demo." >&2
    exit 1
fi
