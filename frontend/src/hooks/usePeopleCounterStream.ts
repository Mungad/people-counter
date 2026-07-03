import { useCallback, useEffect, useRef, useState } from "react";
import type { AppState, StreamPayload } from "../types";
import { initialAppState } from "../types";

const WS_URL =
  import.meta.env.VITE_WS_URL ??
  `${window.location.protocol === "https:" ? "wss" : "ws"}://${window.location.host}/ws/stream`;

const API_BASE = import.meta.env.VITE_API_BASE ?? "";

/**
 * Maintains a persistent WebSocket to /ws/stream.
 *
 * Each inbound JSON message carries:
 *  - base64 JPEG of the annotated frame (YOLO boxes + track IDs already drawn)
 *  - live headcount, cumulative visitors, FPS, and camera health status
 *
 * REST control endpoints mutate backend state; the WebSocket pushes updates so
 * the UI stays in sync without polling.
 */
export function usePeopleCounterStream() {
  const [state, setState] = useState<AppState>(initialAppState);
  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimer = useRef<number | null>(null);

  const applyPayload = useCallback((payload: StreamPayload) => {
    setState((prev) => ({
      ...prev,
      status: payload.status,
      cameraIndex: payload.camera_index,
      fps: payload.fps,
      currentCount: payload.current_count,
      cumulativeCount: payload.cumulative_count,
      errorMessage: payload.error_message ?? null,
      frameDataUrl: payload.frame
        ? `data:image/jpeg;base64,${payload.frame}`
        : prev.frameDataUrl,
    }));
  }, []);

  const connect = useCallback(() => {
    if (wsRef.current?.readyState === WebSocket.OPEN) return;

    const ws = new WebSocket(WS_URL);
    wsRef.current = ws;

    ws.onopen = () => {
      setState((prev) => ({ ...prev, wsConnected: true }));
    };

    ws.onmessage = (event) => {
      const payload = JSON.parse(event.data) as StreamPayload;
      applyPayload(payload);
    };

    ws.onclose = () => {
      setState((prev) => ({ ...prev, wsConnected: false }));
      reconnectTimer.current = window.setTimeout(connect, 1500);
    };

    ws.onerror = () => {
      ws.close();
    };
  }, [applyPayload]);

  useEffect(() => {
    connect();
    return () => {
      if (reconnectTimer.current) window.clearTimeout(reconnectTimer.current);
      wsRef.current?.close();
    };
  }, [connect]);

  const callControl = useCallback(async (path: string, body?: object) => {
    const response = await fetch(`${API_BASE}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: body ? JSON.stringify(body) : undefined,
    });
    if (!response.ok) throw new Error(`Control request failed: ${response.status}`);
    const data = await response.json();
    if (data.state) {
      applyPayload({
        type: "state",
        status: data.state.status,
        camera_index: data.state.camera_index,
        fps: data.state.fps,
        current_count: data.state.current_count,
        cumulative_count: data.state.cumulative_count,
        frame: null,
        error_message: data.state.error_message,
      });
    }
  }, [applyPayload]);

  const start = useCallback(
    () => callControl("/api/control/start", { camera_index: state.cameraIndex }),
    [callControl, state.cameraIndex],
  );

  const pause = useCallback(() => callControl("/api/control/pause"), [callControl]);
  const reset = useCallback(() => callControl("/api/control/reset"), [callControl]);

  const selectCamera = useCallback(
    async (cameraIndex: number) => {
      setState((prev) => ({ ...prev, cameraIndex }));
      await callControl("/api/control/camera", { camera_index: cameraIndex });
    },
    [callControl],
  );

  return { state, start, pause, reset, selectCamera };
}
