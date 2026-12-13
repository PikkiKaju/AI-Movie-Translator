import { Download, Captions } from "lucide-react";

export default function VideoSettings({
  playbackRate,
  onPlaybackRateChange,
  subtitleSize,
  onSubtitleSizeChange,
  subtitleMode,
  onSubtitleModeChange,
  hasOriginalCaptions,
  subtitleUrl,
}) {
  const playbackRates = [0.25,0.5, 0.75, 1, 1.25, 1.5, 1.75, 2];

  return (
    <div className="video-settings-menu">
      <div className="settings-section">
        <label className="settings-label">Playback speed</label>

        <div className="speed-options">
          {playbackRates.map((rate) => (
            <button
              key={rate}
              className={`speed-option ${playbackRate === rate ? "selected" : ""}`}
              onClick={() => onPlaybackRateChange(rate)}
            >
              {`${rate}x`}
            </button>
          ))}
        </div>
      </div>

      <div className="settings-divider" />

      <div className="settings-section">
        <label className="settings-label">Subtitle size</label>

        <div className="subtitle-size-options">
          <button
            className={subtitleSize === 80 ? "selected" : ""}
            onClick={() => onSubtitleSizeChange(80)}
          >
            Small
          </button>

          <button
            className={subtitleSize === 100 ? "selected" : ""}
            onClick={() => onSubtitleSizeChange(100)}
          >
            Medium
          </button>

          <button
            className={subtitleSize === 120 ? "selected" : ""}
            onClick={() => onSubtitleSizeChange(120)}
          >
            Large
          </button>
        </div>
      </div>

      <div className="settings-divider" />

      <div className="subtitle-mode-control">
        <Captions size={18} aria-hidden="true" />
        <label htmlFor="subtitle-mode">Subtitles</label>
        <select
          id="subtitle-mode"
          value={subtitleMode}
          onChange={(event) => onSubtitleModeChange(event.target.value)}
        >
          <option value="simplified">Simplified</option>
          <option value="original" disabled={!hasOriginalCaptions}>Original</option>
          <option value="both" disabled={!hasOriginalCaptions}>Both</option>
          <option value="off">Off</option>
        </select>
      </div>

      {subtitleUrl && (
        <a
          className="settings-action settings-action-centered"
          href={subtitleUrl}
          download
        >
          <Download size={18} />
          <span>Download subtitles</span>
        </a>
      )}
    </div>
  );
}
