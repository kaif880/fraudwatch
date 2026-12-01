"use client";

import { FormEvent, useState } from "react";
import { api, setToken } from "@/lib/api";

export default function Login({ onLogin }: { onLogin: (token: string) => void }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    try {
      const result = await api<{ access_token: string; role: string }>("/api/auth/login", null, {
        method: "POST",
        body: JSON.stringify({ username: form.get("username"), password: form.get("password") }),
      });
      if (result.role === "ingestor") throw new Error("Ingestor accounts can only send events.");
      setToken(result.access_token);
      onLogin(result.access_token);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Login failed");
    } finally {
      setBusy(false);
    }
  }

  const field = "w-full rounded-md border border-gray-300 px-3 py-2";
  return (
    <main className="mx-auto mt-24 max-w-sm px-4">
      <form onSubmit={submit} className="space-y-4 rounded-xl border border-gray-200 bg-white p-6">
        <h1 className="text-xl font-semibold">FraudWatch</h1>
        <label className="block text-sm">Username<input name="username" required autoComplete="username" className={field} /></label>
        <label className="block text-sm">Password<input name="password" type="password" required autoComplete="current-password" className={field} /></label>
        {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
        <button disabled={busy} className="w-full rounded-md bg-gray-900 py-2 text-white disabled:opacity-50">
          {busy ? "Signing in…" : "Sign in"}
        </button>
      </form>
    </main>
  );
}
