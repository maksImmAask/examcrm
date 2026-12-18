import api from "./api";
import { useAuthStore } from "../stores/authStore";

export interface SocketEvent {
  type: string;
  event_id?: string;
  server_time?: string;
  attempt_id?: string | null;
  exam_id?: string;
  version?: number | null;
  event_version?: number;
  data?: Record<string, unknown>;
  [key: string]: unknown;
}

export type ConnectionState = "connecting" | "open" | "closed";

interface SocketOptions {
  path: string;
  onEvent: (event: SocketEvent) => void;
  onState?: (state: ConnectionState) => void;
  onReady?: () => void;
}

const PING_INTERVAL_MS = 20000;
const MAX_RECONNECT_DELAY_MS = 15000;
const FATAL_CODES = new Set([4403, 4413]);

function socketBaseUrl(): string {
  const apiUrl = import.meta.env.VITE_API_URL || "http://localhost:8000/api/v1";
  const url = new URL(apiUrl);
  const protocol = url.protocol === "https:" ? "wss:" : "ws:";
  return `${protocol}//${url.host}`;
}

export function openSocket({ path, onEvent, onState, onReady }: SocketOptions) {
  let socket: WebSocket | null = null;
  let pingTimer: number | undefined;
  let reconnectTimer: number | undefined;
  let attempts = 0;
  let stopped = false;

  const clearTimers = () => {
    window.clearInterval(pingTimer);
    window.clearTimeout(reconnectTimer);
  };

  const scheduleReconnect = () => {
    if (stopped) {
      return;
    }

    const delay = Math.min(1000 * 2 ** attempts, MAX_RECONNECT_DELAY_MS);
    attempts += 1;
    reconnectTimer = window.setTimeout(connect, delay);
  };

  const refreshToken = async () => {
    try {
      await api.get("/auth/me/");
    } catch {
      return;
    }
  };

  function connect() {
    if (stopped) {
      return;
    }

    const token = useAuthStore.getState().access;

    if (!token) {
      onState?.("closed");
      return;
    }

    onState?.("connecting");

    socket = new WebSocket(
      `${socketBaseUrl()}${path}?token=${encodeURIComponent(token)}`,
    );

    socket.onopen = () => {
      attempts = 0;
      onState?.("open");
      pingTimer = window.setInterval(() => {
        if (socket?.readyState === WebSocket.OPEN) {
          socket.send(JSON.stringify({ type: "ping" }));
        }
      }, PING_INTERVAL_MS);
    };

    socket.onmessage = (message) => {
      let event: SocketEvent;

      try {
        event = JSON.parse(message.data);
      } catch {
        return;
      }

      if (event.type === "connection.ready") {
        onReady?.();
      }

      onEvent(event);
    };

    socket.onclose = async (closeEvent) => {
      clearTimers();
      onState?.("closed");

      if (stopped || FATAL_CODES.has(closeEvent.code)) {
        return;
      }

      if (closeEvent.code === 4401) {
        await refreshToken();
      }

      scheduleReconnect();
    };
  }

  connect();

  return () => {
    stopped = true;
    clearTimers();
    socket?.close();
  };
}
