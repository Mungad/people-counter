import { AnalyticsCards } from "./components/AnalyticsCards";
import { ControlPanel } from "./components/ControlPanel";
import { VideoViewport } from "./components/VideoViewport";
import { usePeopleCounterStream } from "./hooks/usePeopleCounterStream";
import "./App.css";

export default function App() {
  const { state, start, pause, reset, selectCamera } = usePeopleCounterStream();

  return (
    <div className="app">
      <header className="app-header">
        <div>
          <h1>People Counter</h1>
          <p>Real-time occupancy tracking with YOLO11 + ByteTrack</p>
        </div>
        <div className="status-pill">
          <span
            className={`status-dot ${state.wsConnected ? "connected" : ""}`}
            aria-hidden
          />
          WebSocket {state.wsConnected ? "Connected" : "Reconnecting…"}
        </div>
      </header>

      <AnalyticsCards
        currentCount={state.currentCount}
        cumulativeCount={state.cumulativeCount}
        fps={state.fps}
        status={state.status}
      />

      {state.errorMessage && (
        <div className="error-banner" role="alert">
          Camera error: {state.errorMessage}
        </div>
      )}

      <div className="dashboard-grid">
        <section className="card">
          <div className="card-header">
            <h2>Live Feed</h2>
          </div>
          <div className="card-body">
            <VideoViewport
              frameDataUrl={state.frameDataUrl}
              status={state.status}
              fps={state.fps}
            />
          </div>
        </section>

        <section className="card">
          <div className="card-header">
            <h2>Controls</h2>
          </div>
          <div className="card-body">
            <ControlPanel
              cameraIndex={state.cameraIndex}
              status={state.status}
              onStart={start}
              onPause={pause}
              onReset={reset}
              onCameraChange={selectCamera}
            />
          </div>
        </section>
      </div>
    </div>
  );
}
