"use client";

import { ChangeEvent, useState } from "react";
import Card from "./Card";
import { api, UploadResult } from "@/lib/api";

export default function Upload({ token, onDone }: { token: string; onDone: () => void }) {
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<UploadResult | null>(null);
  const [error, setError] = useState("");

  async function upload(event: ChangeEvent<HTMLInputElement>) {
    const input = event.target;
    const file = input.files?.[0];
    if (!file) return;
    const body = new FormData();
    body.append("file", file);
    setBusy(true);
    setError("");
    setResult(null);
    try {
      setResult(await api<UploadResult>("/api/events/upload", token, { method: "POST", body }));
      onDone();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Upload failed");
    } finally {
      setBusy(false);
      input.value = "";
    }
  }

  return (
    <Card title="Bulk CSV scoring">
      <p className="mb-2 text-sm text-gray-600">Columns V1–V28 and Amount; event_id is optional. Limit: 20 MB, 50,000 rows.</p>
      <input type="file" accept=".csv,text/csv" onChange={upload} disabled={busy} aria-label="CSV file" className="text-sm" />
      {busy && <p className="mt-2 text-sm">Scoring…</p>}
      {error && <p role="alert" className="mt-2 text-sm text-red-700">{error}</p>}
      {result && (
        <div className="mt-2 text-sm">
          <p>Inserted {result.inserted} · anomalies {result.anomalies} · duplicates {result.duplicates} · rejected {result.rejected}</p>
          <ul className="text-gray-600">{result.errors.map((e) => <li key={e.row}>Row {e.row}: {e.error}</li>)}</ul>
        </div>
      )}
    </Card>
  );
}
