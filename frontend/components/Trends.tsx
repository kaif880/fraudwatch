"use client";

import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import Card from "./Card";
import type { Point } from "@/lib/api";

// Blue and orange pass the colour-vision checks as a pair; red is reserved for anomalies.
const BLUE = "#2a78d6";
const ORANGE = "#eb6834";
const CRITICAL = "#d03b3b";

export default function Trends({ points, longWindow }: { points: Point[]; longWindow: boolean }) {
  const [table, setTable] = useState(false);
  const time = (iso: string) =>
    new Date(iso).toLocaleString([], longWindow
      ? { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }
      : { hour: "2-digit", minute: "2-digit" });
  const label = (value: unknown) => time(String(value));
  const decimals = (value: unknown) => Number(value).toFixed(1);
  const axis = { stroke: "#898781", tick: { fontSize: 11 }, tickLine: false };
  const grid = <CartesianGrid stroke="#e1e0d9" vertical={false} />;
  const x = <XAxis dataKey="bucket" tickFormatter={time} minTickGap={32} {...axis} />;

  const counts = (key: "total" | "anomalies", name: string, color: string) => (
    <ResponsiveContainer width="100%" height={200}>
      <BarChart data={points} syncId="trends">
        {grid}{x}
        <YAxis allowDecimals={false} width={40} {...axis} />
        <Tooltip labelFormatter={label} />
        <Bar dataKey={key} name={name} fill={color} radius={[4, 4, 0, 0]} isAnimationActive={false} />
      </BarChart>
    </ResponsiveContainer>
  );

  const toggle = (
    <button onClick={() => setTable(!table)} className="text-xs underline">{table ? "Show charts" : "Show table"}</button>
  );

  if (table) {
    return (
      <Card title="Trends" action={toggle}>
        <div className="max-h-96 overflow-auto">
          <table className="w-full text-right text-sm tabular-nums">
            <thead><tr><th className="text-left">Time</th><th>Events</th><th>Anomalies</th><th>Avg risk</th><th>Max risk</th></tr></thead>
            <tbody>
              {points.filter((p) => p.total > 0).map((p) => (
                <tr key={p.bucket} className="border-t border-gray-100">
                  <td className="text-left">{time(p.bucket)}</td><td>{p.total}</td><td>{p.anomalies}</td>
                  <td>{p.avg_risk?.toFixed(1)}</td><td>{p.max_risk?.toFixed(1)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    );
  }

  // Counts get separate charts: rare anomalies would vanish on the scale of all events.
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card title="Events scored" action={toggle}>{counts("total", "Events", BLUE)}</Card>
      <Card title="Anomalies">{counts("anomalies", "Anomalies", CRITICAL)}</Card>
      <div className="lg:col-span-2">
        <Card title="Risk score (0–100)">
          <ResponsiveContainer width="100%" height={220}>
            <LineChart data={points} syncId="trends">
              {grid}{x}
              <YAxis domain={[0, 100]} width={40} {...axis} />
              <Tooltip labelFormatter={label} formatter={decimals} />
              <Legend />
              <Line dataKey="max_risk" name="Highest" stroke={ORANGE} strokeWidth={2} dot={{ r: 2 }} isAnimationActive={false} />
              <Line dataKey="avg_risk" name="Average" stroke={BLUE} strokeWidth={2} dot={{ r: 2 }} isAnimationActive={false} />
            </LineChart>
          </ResponsiveContainer>
        </Card>
      </div>
    </div>
  );
}
