"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Alerts from "./Alerts";
import Card from "./Card";
import Trends from "./Trends";
import Upload from "./Upload";
import { api, ApiError, EventRow, Level, Stats } from "@/lib/api";
import { useLiveUpdates } from "@/lib/useLiveUpdates";

const WINDOWS = [[15, "15 min"], [60, "1 hour"], [1440, "24 hours"], [10080, "7 days"]] as const;
const LEVELS: Level[] = ["low", "medium", "high", "critical"];

export default function Dashboard({ token, onLogout }: { token: string; onLogout: () => void }) {
  const [minutes, setMinutes] = useState(60);
  const [stats, setStats] = useState<Stats | null>(null);
  const [alerts, setAlerts] = useState<EventRow[]>([]);
  const [events, setEvents] = useState<EventRow[]>([]);
  const [error, setError] = useState("");
  const latest = useRef(0);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const fail = useCallback((e: unknown) => {
    if (e instanceof ApiError && e.status === 401) onLogout();
    else setError(e instanceof Error ? e.message : "Request failed");
  }, [onLogout]);

  const load = useCallback(async () => {
    const request = ++latest.current;
    try {
      const [s, a, r] = await Promise.all([
        api<Stats>(`/api/stats?minutes=${minutes}`, token),
        api<EventRow[]>("/api/alerts?limit=50", token),
        api<EventRow[]>("/api/events?limit=15", token),
      ]);
      if (request !== latest.current) return; // a newer request has started
      setStats(s); setAlerts(a); setEvents(r); setError("");
    } catch (e) {
      fail(e);
    }
  }, [minutes, token, fail]);

  // Throttle: at most one reload per second, however many events arrive.
  const loadRef = useRef(load);
  loadRef.current = load;
  const schedule = useCallback(() => {
    if (timer.current) return;
    timer.current = setTimeout(() => {
      timer.current = null;
      loadRef.current();
    }, 1000);
  }, []);
  const connected = useLiveUpdates(token, schedule, onLogout);

  useEffect(() => {
    load();
    // The time window moves even when no events arrive.
    const interval = setInterval(load, 30_000);
    return () => clearInterval(interval);
  }, [load]);
  useEffect(() => () => { if (timer.current) clearTimeout(timer.current); }, []);

  async function acknowledge(id: number) {
    try {
      await api(`/api/alerts/${id}/ack`, token, { method: "POST" });
      load();
    } catch (e) {
      fail(e);
    }
  }

  const s = stats?.summary;
  const tiles: [string, string][] = s ? [
    ["Events scored", s.total.toLocaleString()],
    ["Anomalies", s.anomalies.toLocaleString()],
    ["Anomaly rate", `${(s.anomaly_rate * 100).toFixed(2)}%`],
    ["Average risk", s.avg_risk === null ? "—" : s.avg_risk.toFixed(1)],
    ["Flagged amount", s.flagged_amount.toLocaleString(undefined, { maximumFractionDigits: 2 })],
    ["Open alerts (all time)", s.open_alerts.toLocaleString()],
  ] : [];
  const levelTotal = LEVELS.reduce((sum, l) => sum + (stats?.levels[l] ?? 0), 0);

  return (
    <main className="mx-auto max-w-6xl space-y-4 p-4">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold">FraudWatch</h1>
          <p className="text-xs text-gray-600">{connected ? "● Live" : "○ Reconnecting…"}{stats && ` · model ${stats.model.version}`}</p>
        </div>
        <div className="flex items-center gap-3 text-sm">
          <select value={minutes} onChange={(e) => setMinutes(Number(e.target.value))} aria-label="Time window"
            className="rounded-md border border-gray-300 bg-white px-2 py-1">
            {WINDOWS.map(([value, name]) => <option key={value} value={value}>Last {name}</option>)}
          </select>
          <button onClick={onLogout} className="underline">Sign out</button>
        </div>
      </header>

      {stats?.model.synthetic && (
        <p role="status" className="rounded-md border border-amber-400 bg-amber-50 p-3 text-sm">
          Demo model trained on synthetic data. Its scores say nothing about real fraud.
        </p>
      )}
      {error && <p role="alert" className="rounded-md border border-red-300 bg-red-50 p-3 text-sm">{error}</p>}

      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-6">
        {tiles.map(([name, value]) => (
          <div key={name} className="rounded-xl border border-gray-200 bg-white p-3">
            <p className="text-xs text-gray-600">{name}</p>
            <p className="text-2xl font-semibold">{value}</p>
          </div>
        ))}
      </div>

      {stats && stats.insights.length > 0 && (
        <Card title="Insights">
          <ul className="space-y-1 text-sm">
            {stats.insights.map((i) => (
              <li key={i.message} className={i.severity === "critical" ? "font-semibold" : ""}>
                {i.severity === "critical" ? "▲ Critical: " : "ℹ "}{i.message}
              </li>
            ))}
          </ul>
        </Card>
      )}

      {stats && <Trends points={stats.timeseries} longWindow={minutes > 60 * 12} />}

      <div className="grid gap-4 lg:grid-cols-2">
        <Alerts alerts={alerts} onAck={acknowledge} />
        <div className="space-y-4">
          <Card title="Risk levels">
            {LEVELS.map((level) => {
              const count = stats?.levels[level] ?? 0;
              return (
                <div key={level} className="mb-2 grid grid-cols-[5rem_1fr_4rem] items-center gap-2 text-sm">
                  <span className="capitalize">{level}</span>
                  <div className="h-3"><div className="h-3 rounded-r bg-[#2a78d6]" style={{ width: `${levelTotal ? (count / levelTotal) * 100 : 0}%` }} /></div>
                  <span className="text-right tabular-nums">{count}</span>
                </div>
              );
            })}
          </Card>
          <Upload token={token} onDone={load} />
        </div>
      </div>

      <Card title="Latest events">
        <div className="overflow-x-auto">
          <table className="w-full text-sm tabular-nums">
            <thead><tr className="text-left"><th>Time</th><th>Source</th><th>Amount</th><th>Risk</th><th>Result</th></tr></thead>
            <tbody>
              {events.map((e) => (
                <tr key={e.id} className="border-t border-gray-100">
                  <td className="py-1">{new Date(e.created_at).toLocaleTimeString()}</td>
                  <td>{e.source}</td><td>{e.amount.toFixed(2)}</td><td>{e.risk_score.toFixed(1)}</td>
                  <td className={e.is_anomaly ? "font-semibold" : ""}>{e.is_anomaly ? "▲ Anomaly" : "Normal"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </main>
  );
}
