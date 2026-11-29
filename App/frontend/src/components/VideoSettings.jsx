import { Download, Captions } from "lucide-react";

export default function VideoSettings({
  playbackRate,
  onPlaybackRateChange,
  subtitleSize,
  onSubtitleSizeChange,
  subtitlesVisible,
  onToggleSubtitles,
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
            className={subtitleSize === 95 ? "selected" : ""}
            onClick={() => onSubtitleSizeChange(95)}
          >
            Small
          </button>

          <button
            className={subtitleSize === 120 ? "selected" : ""}
            onClick={() => onSubtitleSizeChange(120)}
          >
            Medium
          </button>

          <button
            className={subtitleSize === 170 ? "selected" : ""}
            onClick={() => onSubtitleSizeChange(170)}
          >
            Large
          </button>
        </div>
      </div>

      <div className="settings-divider" />

      <button className="settings-action" onClick={onToggleSubtitles}>
        <Captions size={18} />
        <span>{subtitlesVisible ? "Hide subtitles" : "Show subtitles"}</span>
      </button>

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