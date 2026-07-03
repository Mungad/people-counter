export type StreamStatus = "stopped" | "running" | "paused" | "error";

export interface StreamPayload {
  type: "frame" | "state";
  status: StreamStatus;
  camera_index: number;
  fps: number;
  current_count: number;
  cumulative_count: number;
  frame: string | null;
  error_message?: string | null;
}

export interface AppState {
  status: StreamStatus;
  cameraIndex: number;
  fps: number;
  currentCount: number;
  cumulativeCount: number;
  frameDataUrl: string | null;
  errorMessage: string | null;
  wsConnected: boolean;
}

export const initialAppState: AppState = {
  status: "stopped",
  cameraIndex: 0,
  fps: 0,
  currentCount: 0,
  cumulativeCount: 0,
  frameDataUrl: null,
  errorMessage: null,
  wsConnected: false,
};
