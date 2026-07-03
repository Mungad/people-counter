interface VideoViewportProps {
  frameDataUrl: string | null;
  status: string;
  fps: number;
}

/**
 * Center-stage live feed.
 *
 * The backend draws YOLO bounding boxes and ByteTrack IDs onto each frame
 * before JPEG-encoding and streaming over WebSocket; the browser simply renders
 * the latest data URL in an <img> for minimal UI lag.
 */
export function VideoViewport({ frameDataUrl, status, fps }: VideoViewportProps) {
  return (
    <div className="video-viewport">
      {frameDataUrl ? (
        <img src={frameDataUrl} alt="Live annotated people tracking feed" />
      ) : (
        <div className="video-placeholder">
          <p>No video frame yet.</p>
          <p>Press <strong>Start Stream</strong> to begin camera capture.</p>
        </div>
      )}
      <div className="video-overlay-badge">
        {status.toUpperCase()} · {fps.toFixed(1)} FPS
      </div>
    </div>
  );
}
