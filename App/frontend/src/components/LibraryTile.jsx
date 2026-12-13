import { Play, Trash2 } from "lucide-react";
import { useRef, useState } from "react";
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
  onRename,
}) {
  const canPlay = mediaStatus === "ready" && (status === "ready" || status === "completed");
  const numericProgress = Number(progress);
  const progressValue = canPlay
    ? Math.max(0, Math.min(100, Number.isFinite(numericProgress) ? numericProgress : 0))
    : 0;
    
  const navigate = useNavigate();
  const [isEditingTitle, setIsEditingTitle] = useState(false);
  const [titleDraft, setTitleDraft] = useState(title);
  const savingTitleRef = useRef(false);
  const cancellingRenameRef = useRef(false);

  function handlePlay() {
    navigate(`/player/${videoId}/${subtitleId}/${status}`);
  }

  function startRenaming() {
    setTitleDraft(title);
    setIsEditingTitle(true);
  }

  async function saveTitle() {
    if (savingTitleRef.current || cancellingRenameRef.current) return;

    const nextTitle = titleDraft.trim();
    if (nextTitle === title) {
      setIsEditingTitle(false);
      return;
    }

    savingTitleRef.current = true;
    try {
      if (await onRename?.(videoId, nextTitle)) {
        setIsEditingTitle(false);
      }
    } finally {
      savingTitleRef.current = false;
    }
  }

  function cancelRenaming() {
    cancellingRenameRef.current = true;
    setTitleDraft(title);
    setIsEditingTitle(false);
    window.setTimeout(() => {
      cancellingRenameRef.current = false;
    }, 0);
  }

  function handleTitleBlur() {
    if (cancellingRenameRef.current) {
      cancellingRenameRef.current = false;
      return;
    }
    saveTitle();
  }

  function handleTitleKeyDown(event) {
    if (event.key === "Enter") {
      event.preventDefault();
      saveTitle();
    } else if (event.key === "Escape") {
      event.preventDefault();
      cancelRenaming();
    }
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
          {isEditingTitle ? (
            <input
              autoFocus
              aria-label="Video title"
              className="library-tile-title-input"
              maxLength={255}
              value={titleDraft}
              onChange={(event) => setTitleDraft(event.target.value)}
              onBlur={handleTitleBlur}
              onKeyDown={handleTitleKeyDown}
            />
          ) : (
            <span
              className="library-tile-title"
              title="Double-click to rename"
              role="button"
              tabIndex={0}
              onDoubleClick={startRenaming}
              onKeyDown={(event) => {
                if (event.key === "Enter") startRenaming();
              }}
            >
              {title}
            </span>
          )}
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
