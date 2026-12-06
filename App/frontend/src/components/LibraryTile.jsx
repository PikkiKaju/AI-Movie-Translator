import { Play, Trash2 } from "lucide-react";
import { useNavigate } from "react-router-dom";

export default function LibraryTile({
  videoId,
  title,
  mediaStatus,
  subtitleId,
  language,
  level,
  status,
  error,
  progress = 0,
  onClickDelete,
}) {
  const canPlay = mediaStatus === "ready" && (status === "ready" || status === "completed");
  const numericProgress = Number(progress);
  const progressValue = canPlay
    ? Math.max(0, Math.min(100, Number.isFinite(numericProgress) ? numericProgress : 0))
    : 0;
    
  const navigate = useNavigate();

  function handlePlay() {
    navigate(`/player/${videoId}/${subtitleId}/${status}`);
  }

  function handleDelete() {
    if (window.confirm(`Are you sure you want to delete "${title}" with its subtitles?`)) {
      onClickDelete?.(videoId);
    }
  }

  return (
    <article className={`library-tile ${canPlay ? "ready" : "unavailable"}`}>
      <div className="library-tile-main">
        <div className="library-tile-info">
          <span className="library-tile-title">{title}</span>
        </div>

        <div className="library-tile-bottom-row">
          <div className="library-tile-meta-row">
            <span className="library-tile-meta">{language} · {level}</span>
            <span className="library-tile-status" title={error || undefined}>
              {mediaStatus === "failed" ? "failed" : status}
            </span>
          </div>

          <div className="library-tile-actions">
            <button
              type="button"
              className="tile-action play"
              aria-label={`Play ${title}`}
              disabled={!canPlay}
              onClick={() => handlePlay()}
            >
              <Play size={16} />
            </button>

            <button
              type="button"
              className="tile-action delete"
              aria-label={`Delete ${title}`}
              onClick={handleDelete}
            >
              <Trash2 size={16} />
            </button>
          </div>
        </div>
      </div>

      <div
        className="library-tile-progress"
        role="progressbar"
        aria-label={`Progress: ${progressValue}%`}
        aria-valuenow={progressValue}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <div style={{ width: `${progressValue}%` }} />
      </div>
    </article>
  );
}
