interface AnalyticsCardsProps {
  currentCount: number;
  cumulativeCount: number;
  fps: number;
  status: string;
}

/** High-visibility stat cards for live occupancy and system health. */
export function AnalyticsCards({
  currentCount,
  cumulativeCount,
  fps,
  status,
}: AnalyticsCardsProps) {
  const statusLabel =
    status === "running"
      ? "Streaming"
      : status === "paused"
        ? "Paused"
        : status === "error"
          ? "Error"
          : "Idle";

  return (
    <section className="analytics-grid">
      <article className="stat-card">
        <div className="stat-label">Live Headcount</div>
        <div className="stat-value success">{currentCount}</div>
        <div className="stat-sub">Unique track IDs in current frame</div>
      </article>

      <article className="stat-card">
        <div className="stat-label">Total Unique Visitors</div>
        <div className="stat-value accent">{cumulativeCount}</div>
        <div className="stat-sub">Cumulative since session start / reset</div>
      </article>

      <article className="stat-card">
        <div className="stat-label">System FPS / Status</div>
        <div className="stat-value">{fps.toFixed(1)}</div>
        <div className="stat-sub">Camera: {statusLabel}</div>
      </article>
    </section>
  );
}
