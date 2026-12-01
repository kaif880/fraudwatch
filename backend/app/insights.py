"""Plain rule-based alert insights."""

SPIKE_MIN_ANOMALIES = 5
SPIKE_RATIO = 2.0


def rate(part: int, total: int) -> float:
    return part / total if total else 0.0


def build_insights(summary: dict, top_unusual: list[dict]) -> list[dict]:
    out: list[dict] = []
    current = rate(summary["anomalies"], summary["total"])
    previous = rate(summary["previous_anomalies"], summary["previous_total"])
    if summary["anomalies"] >= SPIKE_MIN_ANOMALIES:
        if not summary["previous_total"]:
            out.append({"severity": "info", "message": "No earlier traffic to compare the anomaly rate against."})
        elif current >= SPIKE_RATIO * previous:
            out.append({
                "severity": "critical",
                "message": f"Anomaly rate spike: {current:.1%} now, {previous:.1%} in the previous window.",
            })
    if top_unusual:
        names = ", ".join(f"{r['feature']} ({r['count']})" for r in top_unusual[:3])
        out.append({"severity": "info", "message": f"Most often unusual among flagged events: {names}."})
    return out
