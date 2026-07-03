interface ControlPanelProps {
  cameraIndex: number;
  status: string;
  onStart: () => void;
  onPause: () => void;
  onReset: () => void;
  onCameraChange: (index: number) => void;
}

/** Interactive controls for stream lifecycle and camera selection. */
export function ControlPanel({
  cameraIndex,
  status,
  onStart,
  onPause,
  onReset,
  onCameraChange,
}: ControlPanelProps) {
  const isRunning = status === "running";

  return (
    <div className="control-panel">
      <div className="control-group">
        <label htmlFor="camera-select">Camera Index</label>
        <select
          id="camera-select"
          className="select"
          value={cameraIndex}
          onChange={(e) => onCameraChange(Number(e.target.value))}
        >
          <option value={0}>Camera 0 (default)</option>
          <option value={1}>Camera 1</option>
          <option value={2}>Camera 2</option>
        </select>
      </div>

      <div className="control-group">
        <label>Stream Controls</label>
        <div className="control-row">
          <button className="btn btn-primary" onClick={onStart} disabled={isRunning}>
            Start Stream
          </button>
          <button className="btn" onClick={onPause} disabled={!isRunning}>
            Pause
          </button>
          <button className="btn btn-danger" onClick={onReset}>
            Reset Cumulative Counter
          </button>
        </div>
      </div>

      <p className="architecture-note">
        Pipeline: webcam frame → <code>YOLO.track(persist=True, bytetrack)</code> →
        person-only IDs → metrics → WebSocket JPEG → dashboard.
      </p>
    </div>
  );
}
