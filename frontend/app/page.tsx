"use client";

import { useCallback, useEffect, useState } from "react";
import Dashboard from "@/components/Dashboard";
import Login from "@/components/Login";
import { clearToken, getToken } from "@/lib/api";

export default function Page() {
  // undefined = not read from storage yet (avoids a server/client mismatch).
  const [token, setToken] = useState<string | null | undefined>(undefined);
  useEffect(() => setToken(getToken()), []);
  const logout = useCallback(() => {
    clearToken();
    setToken(null);
  }, []);

  if (token === undefined) return null;
  return token ? <Dashboard token={token} onLogout={logout} /> : <Login onLogin={setToken} />;
}
