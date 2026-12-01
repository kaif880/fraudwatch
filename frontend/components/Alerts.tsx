import Card from "./Card";
import type { EventRow } from "@/lib/api";

export default function Alerts({ alerts, onAck }: { alerts: EventRow[]; onAck: (id: number) => void }) {
  return (
    <Card title="Open alerts (latest 50)">
      {alerts.length === 0 && <p className="text-sm text-gray-600">No open alerts.</p>}
      <ul className="max-h-96 divide-y divide-gray-100 overflow-auto">
        {alerts.map((a) => (
          <li key={a.id} className="flex items-start justify-between gap-3 py-2 text-sm">
            <div className="min-w-0">
              <p className="font-medium">
                <span aria-hidden className="text-[#d03b3b]">▲ </span>
                {a.risk_level.toUpperCase()} · risk {a.risk_score.toFixed(1)} · amount {a.amount.toFixed(2)}
              </p>
              <p className="truncate text-gray-600">
                #{a.id} {a.external_id ?? a.source} · {new Date(a.created_at).toLocaleString()}
              </p>
              {a.unusual_features.length > 0 && (
                <p className="text-gray-600">
                  Unusual inputs: {a.unusual_features.map((f) => `${f.feature} (${f.deviation > 0 ? "+" : ""}${f.deviation}σ)`).join(", ")}
                </p>
              )}
            </div>
            <button onClick={() => onAck(a.id)} className="shrink-0 rounded-md border border-gray-300 px-2 py-1">Acknowledge</button>
          </li>
        ))}
      </ul>
    </Card>
  );
}
