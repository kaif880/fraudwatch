import { useEffect, useRef, useState } from "react";
import { API_URL } from "./api";

/** Reads the SSE stream with fetch, because EventSource cannot send an Authorization header. */
export function useLiveUpdates(token: string, onUpdate: () => void, onUnauthorized: () => void) {
  const [connected, setConnected] = useState(false);
  const handlers = useRef({ onUpdate, onUnauthorized });
  handlers.current = { onUpdate, onUnauthorized };

  useEffect(() => {
    const abort = new AbortController();
    let retry: ReturnType<typeof setTimeout>;

    async function connect() {
      try {
        const response = await fetch(`${API_URL}/api/stream`, {
          headers: { Authorization: `Bearer ${token}` },
          signal: abort.signal,
        });
        if (response.status === 401) return handlers.current.onUnauthorized();
        if (!response.ok || !response.body) throw new Error("stream failed");
        setConnected(true);
        handlers.current.onUpdate(); // catch up on anything missed while disconnected
        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";
        for (;;) {
          const { done, value } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          const parts = buffer.split("\n\n");
          buffer = parts.pop() ?? "";
          if (parts.some((p) => p.startsWith("event: update"))) handlers.current.onUpdate();
        }
      } catch {
        // network error or abort: handled below
      }
      if (!abort.signal.aborted) {
        setConnected(false);
        retry = setTimeout(connect, 3000);
      }
    }

    connect();
    return () => {
      abort.abort();
      clearTimeout(retry);
    };
  }, [token]);

  return connected;
}
