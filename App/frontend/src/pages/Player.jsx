import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import {
  ArrowLeft, Play, Pause, SkipBack, SkipForward,
  Settings, Maximize, Minimize, Volume2
} from "lucide-react";
import VideoSettings from "../components/VideoSettings";
import "../styles/watch.css";

export default function WatchPage() {
  const { videoId, subtitleId } = useParams();
  return <VideoPlayer key={`${videoId}/${subtitleId}`} videoId={videoId} subtitleId={subtitleId} />;
}

function VideoPlayer({ videoId, subtitleId }) {
  const navigate = useNavigate();

  const videoRef = useRef(null);
  const controlsTimeoutRef = useRef(null);
  const [video, setVideo] = useState(null);
  const [subtitle, setSubtitle] = useState(null);

  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [streamStatus, setStreamStatus] = useState(null);
  const [subtitleError, setSubtitleError] = useState("");
  const [readyThrough, setReadyThrough] = useState(0);

  const [isPlaying, setIsPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [volume, setVolume] = useState(1);

  const [settingsOpen, setSettingsOpen] = useState(false);
  const [playbackRate, setPlaybackRate] = useState(1);
  const [subtitleSize, setSubtitleSize] = useState(100);
  const [activeCaptions, setActiveCaptions] = useState({ simplified: "", original: "" });
  const [subtitleMode, setSubtitleMode] = useState("simplified");
  const [hasOriginalCaptions, setHasOriginalCaptions] = useState(false);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [controlsVisible, setControlsVisible] = useState(true);
  const [isSavingProgress, setIsSavingProgress] = useState(false);


  useEffect(() => {
    const controller = new AbortController();
    async function fetchVideo() {
      try {
        const response = await fetch("/api/library/", {
          credentials: "same-origin",
          signal: controller.signal,
        });

        if (!response.ok) {
          throw new Error("Could not load video library.");
        }

        const data = await response.json();

        if (!Array.isArray(data)) {
          throw new Error("Invalid library data.");
        }

        const selectedVideo = data.find(
          (item) => String(item.id) === String(videoId)
        );

        if (!selectedVideo) {
          throw new Error("Video not found :(");
        }

        const selectedSubtitle = (selectedVideo.subtitles ?? []).find(
          (item) => String(item.id) === String(subtitleId)
        );

        if (!selectedSubtitle) {
          throw new Error("Subtitles not found.");
        }

        setVideo(selectedVideo);
        setSubtitle(selectedSubtitle);
      } catch (err) {
        if (!controller.signal.aborted) {
          setError(err instanceof Error ? err.message : "Something went wrong.");
        }
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }

    fetchVideo();
    return () => controller.abort();
  }, [videoId, subtitleId]);

  useEffect(() => {
    const player = videoRef.current;

    if (!player || !subtitle || loading) return;

    const track = player.addTextTrack("subtitles", "Live subtitles", subtitle.language);
    track.mode = "hidden";
    const received = new Set();
    const originals = new Map();

    const updateActiveCues = () => {
      const activeCues = Array.from(track.activeCues ?? []);
      setActiveCaptions({
        simplified: activeCues.map((cue) => cue.text).join("\n"),
        original: activeCues.map((cue) => originals.get(cue.id)).filter(Boolean).join("\n"),
      });
    };

    track.addEventListener("cuechange", updateActiveCues);
    const eventSource = new EventSource(
      `/api/subtitles/${encodeURIComponent(subtitle.id)}/realtime/`,
      { withCredentials: true }
    );

    eventSource.onmessage = (event) => {
      let data;
      try {
        data = JSON.parse(event.data);
      } catch {
        return;
      }
      if (!data) return;

      if (Number.isFinite(data.ready_through)) {
        setReadyThrough((current) => Math.max(current, data.ready_through));
      }

      if (data.type === "subtitle_chunk" && Array.isArray(data.cues)) {
        for (const item of data.cues) {
          if (!item) continue;
          const { id, start, end, text } = item;
          if (
            !Number.isInteger(id) ||
            received.has(id) ||
            !Number.isFinite(start) ||
            !Number.isFinite(end) ||
            start < 0 ||
            end <= start ||
            typeof text !== "string" ||
            !text.trim()
          ) continue;

          const cue = new VTTCue(start, end, text);
          cue.id = String(id);
          if (typeof item.original_text === "string" && item.original_text.trim()) {
            originals.set(cue.id, item.original_text);
          }
          track.addCue(cue);
          received.add(id);
        }
        if (originals.size) setHasOriginalCaptions(true);
        updateActiveCues();
      } else if (data.type === "processing_complete") {
        setStreamStatus("completed");
        eventSource.close();
      } else if (data.type === "processing_failed") {
        setStreamStatus("failed");
        setSubtitleError(data.error || "Subtitle processing failed.");
        eventSource.close();
      }
    };

    return () => {
      eventSource.close();
      track.removeEventListener("cuechange", updateActiveCues);
      for (const cue of Array.from(track.cues ?? [])) track.removeCue(cue);
      track.mode = "disabled";
    };
  }, [subtitle, loading]);

  const togglePlay = useCallback(() => {
    const player = videoRef.current;
    if (!player) return;

    if (player.paused) {
      player.play().catch(() => {});
    } else {
      player.pause();
    }
  }, []);

  const skip = useCallback((seconds) => {
    const player = videoRef.current;
    if (!player) return;

    const targetTime = player.currentTime + seconds;
    const maxTime = Number.isFinite(player.duration) && player.duration > 0
      ? player.duration
      : Number.POSITIVE_INFINITY;
    player.currentTime = Math.max(0, Math.min(maxTime, targetTime));
  }, []);

  const handleProgress = (e) => {
    const player = videoRef.current;
    if (!player) return;

    const nextTime = Number(e.currentTarget.value);
    if (!Number.isFinite(nextTime)) return;

    player.currentTime = nextTime;
    setCurrentTime(nextTime);
  };

  const handleVolumeChange = (e) => {
    const player = videoRef.current;
    const nextVolume = Number(e.currentTarget.value);
    if (!player || !Number.isFinite(nextVolume)) return;

    player.volume = nextVolume;
    setVolume(nextVolume);
  };

  const handleSpeedChange = (rate) => {
    setPlaybackRate(rate);

    if (videoRef.current) {
      videoRef.current.playbackRate = rate;
    }
  };

  const handleSubtitleSizeChange = (size) => {
    setSubtitleSize(size);
  };

  const handleFullscreen = () => {
    const container = videoRef.current?.parentElement;

    if (document.fullscreenElement) {
      document.exitFullscreen();
    } else if (container?.requestFullscreen) {
      container.requestFullscreen();
    }
  };

  const handleFullscreenActivity = () => {
    if (!document.fullscreenElement) return;

    setControlsVisible(true);
    window.clearTimeout(controlsTimeoutRef.current);
    controlsTimeoutRef.current = window.setTimeout(() => {
      setControlsVisible(false);
    }, 2000);
  };

  useEffect(() => {
    function updateFullscreenState() {
      const fullscreen = Boolean(document.fullscreenElement);
      setIsFullscreen(fullscreen);
      setControlsVisible(true);
      window.clearTimeout(controlsTimeoutRef.current);

      if (fullscreen) {
        controlsTimeoutRef.current = window.setTimeout(() => {
          setControlsVisible(false);
        }, 2000);
      }
    }

    document.addEventListener("fullscreenchange", updateFullscreenState);
    return () => {
      document.removeEventListener("fullscreenchange", updateFullscreenState);
      window.clearTimeout(controlsTimeoutRef.current);
    };
  }, []);

  const formatTime = (time) => {
    if (!Number.isFinite(time)) return "0:00";

    const hours = Math.floor(time / 3600);
    const minutes = Math.floor((time % 3600) / 60);
    const seconds = Math.floor(time % 60);

    return hours > 0
      ? `${hours}:${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`
      : `${minutes}:${String(seconds).padStart(2, "0")}`;
  };

  async function handleExitVideo() {
    const player = videoRef.current;
    if (!player) {
      navigate(-1);
      return;
    }

    if (isSavingProgress) return;
    setIsSavingProgress(true);

    const controller = new AbortController();
    const timeoutId = window.setTimeout(() => controller.abort(), 3000);
    let saveError;

    try {
      const csrfResponse = await fetch("/api/csrf/", {
        credentials: "same-origin",
        signal: controller.signal,
      });
      if (!csrfResponse.ok) {
        throw new Error(`Could not get CSRF token (${csrfResponse.status}).`);
      }
      const { csrfToken } = await csrfResponse.json();

      const response = await fetch(
        `/api/videos/${encodeURIComponent(videoId)}/progress/`,
        {
          method: "POST",
          credentials: "same-origin",
          headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": csrfToken,
          },
          body: JSON.stringify({
            current_time: Number.isFinite(player.currentTime) ? player.currentTime : 0,
            duration: Number.isFinite(player.duration) ? player.duration : 0,
            is_completed: player.ended,
            subtitle_id: subtitleId,
          }),
          signal: controller.signal,
        },
      );
      if (!response.ok) {
        const result = await response.json().catch(() => ({}));
        throw new Error(result.detail || `Could not save playback progress (${response.status}).`);
      }
    } catch (requestError) {
      saveError = requestError instanceof Error
        ? requestError.message
        : "Could not save playback progress.";
    } finally {
      window.clearTimeout(timeoutId);
      setIsSavingProgress(false);
    }

    if (saveError) {
      window.alert(`Playback progress was not saved: ${saveError}. Leaving the player anyway.`);
    }
    navigate(-1);
  }

  useEffect(() => {
    function handleKeyDown(e) {
      const target = e.target;

      if (
        target instanceof HTMLElement &&
        ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName)
      ) {
        return;
      }

      if (e.code === "Space") {
        e.preventDefault();
        togglePlay();
      }

      if (e.key === "ArrowLeft") {
        skip(-10);
      }

      if (e.key === "ArrowRight") {
        skip(10);
      }
    }

    window.addEventListener("keydown", handleKeyDown);

    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [togglePlay, skip]);

  if (loading) {
    return (
      <div className="watch-page">
        <main className="watch-main">
          <div className="watch-message">Loading video...</div>
        </main>
      </div>
    );
  }

  if (error || !video || !subtitle) {
    return (
      <div className="watch-page">
        <main className="watch-main">
          <button className="watch-back" onClick={handleExitVideo}>
            <ArrowLeft size={30} />
          </button>
          <div className="watch-message watch-error">{error}</div>
        </main>
      </div>
    );
  }

  const videoUrl = `/api/videos/${encodeURIComponent(videoId)}/stream/`;
  const subtitleStatus = streamStatus ?? subtitle.status;
  const isPreparingSubtitles = ["pending", "processing", "ready"].includes(subtitleStatus);
  const captionCoverage = Math.max(readyThrough, subtitle.ready_through ?? 0);
  const captionNotice = subtitleStatus === "failed"
    ? subtitleError || subtitle.error || "Subtitle processing failed."
    : isPreparingSubtitles && currentTime >= captionCoverage
      ? "Subtitles are still being prepared for this part."
      : "";
  const timelineDuration = Number.isFinite(duration) && duration > 0 ? duration : 0;
  const timelinePosition = Number.isFinite(currentTime)
    ? Math.min(currentTime, timelineDuration)
    : 0;
  const showBoth = subtitleMode === "both";
  const originalCaption = showBoth || subtitleMode === "original" ? activeCaptions.original : "";
  const simplifiedCaption = showBoth || subtitleMode === "simplified" ? activeCaptions.simplified : "";

  return (
    <div className="watch-page">

      <main className="watch-main">
        <header className="watch-header">
          <button
            className="watch-back"
            onClick={handleExitVideo}
            disabled={isSavingProgress}
            aria-label="Go back"
          >
            <ArrowLeft size={20} />
          </button>

          <div className="watch-heading">
            <h1 className="watch-title">{video.title}</h1>
            <span className="watch-subtitle-info">
              {subtitle.language} · {subtitle.language_level}
            </span>
          </div>
        </header>

        <section className="watch-content">
          <div
            className={`video-container ${isFullscreen && !controlsVisible ? "controls-hidden" : ""}`}
            onPointerMove={handleFullscreenActivity}
            onPointerDown={handleFullscreenActivity}
          >
            <video
              ref={videoRef}
              className="video-player"
              src={videoUrl}
              preload="metadata"
              onPlay={() => setIsPlaying(true)}
              onPause={() => setIsPlaying(false)}
              onSeeking={() => setCurrentTime(videoRef.current?.currentTime ?? 0)}
              onSeeked={(event) => {
                const player = event.currentTarget;
                setCurrentTime(player.currentTime);
                if (isPreparingSubtitles && player.currentTime >= captionCoverage) player.pause();
              }}
              onTimeUpdate={() => setCurrentTime(videoRef.current?.currentTime ?? 0)}
              onLoadedMetadata={() => {
                const player = videoRef.current;
                if (!player) return;

                const videoDuration = player.duration;
                setDuration(videoDuration);

                const savedTime = Number(video.progress?.current_time);
                if (
                  !video.progress?.is_completed &&
                  Number.isFinite(savedTime) &&
                  savedTime > 0 &&
                  Number.isFinite(videoDuration) &&
                  videoDuration > 0
                ) {
                  const resumeTime = Math.min(savedTime, Math.max(videoDuration - 0.1, 0));
                  player.currentTime = resumeTime;
                  setCurrentTime(resumeTime);
                }
              }}
              onDurationChange={() => setDuration(videoRef.current?.duration ?? 0)}
              onVolumeChange={() => setVolume(videoRef.current?.volume ?? 1)}
            >
              Your browser does not support video playback.
            </video>

            {(originalCaption || simplifiedCaption) && (
              <div
                className={`subtitle-overlay ${controlsVisible ? "controls-visible" : "controls-hidden"}`}
                style={{ fontSize: `${subtitleSize}%` }}
                aria-live="off"
              >
                {originalCaption && (
                  <div>
                    {showBoth && <span className="subtitle-track-label">Original</span>}
                    {originalCaption}
                  </div>
                )}
                {simplifiedCaption && (
                  <div>
                    {showBoth && <span className="subtitle-track-label">Simplified</span>}
                    {simplifiedCaption}
                  </div>
                )}
              </div>
            )}

            <div className="video-controls">
              <div className="video-progress">
                <input
                  type="range"
                  className="progress-slider"
                  min={0}
                  max={timelineDuration}
                  step="0.1"
                  value={timelinePosition}
                  onChange={handleProgress}
                  disabled={timelineDuration === 0}
                  aria-label="Video progress"
                />
              </div>

              <div className="video-controls-row">
                <div className="controls-left">
                  <button onClick={togglePlay} aria-label="Play or pause">
                    {isPlaying ? <Pause /> : <Play />}
                  </button>

                  <button onClick={() => skip(-10)} aria-label="Back 10 seconds">
                    <SkipBack />
                  </button>

                  <button onClick={() => skip(10)} aria-label="Forward 10 seconds">
                    <SkipForward />
                  </button>
                  <div className="volume-control">
                    <Volume2 size={19} />
                      <input
                        type="range"
                        className="volume-slider"
                        min={0}
                        max={1}
                        step="0.01"
                        value={volume}
                        onChange={handleVolumeChange}
                        aria-label="Volume"
                        style={{ marginLeft: "7px" }}
                      />
                  </div>

                  <span className="video-time">
                    {formatTime(currentTime)} / {formatTime(duration)}
                  </span>
                </div>

                <div className="controls-right">

                  <div className="settings-wrapper">
                    <button
                      onClick={() => setSettingsOpen((current) => !current)}
                      aria-label="Video settings"
                    >
                      <Settings />
                    </button>

                    {settingsOpen && (
                      <VideoSettings
                        playbackRate={playbackRate}
                        onPlaybackRateChange={handleSpeedChange}
                        subtitleSize={subtitleSize}
                        onSubtitleSizeChange={handleSubtitleSizeChange}
                        subtitleMode={subtitleMode}
                        onSubtitleModeChange={setSubtitleMode}
                        hasOriginalCaptions={hasOriginalCaptions}
                        subtitleUrl={subtitle.subtitle_url}
                      />
                    )}
                  </div>

                  <button
                    onClick={handleFullscreen}
                    aria-label={isFullscreen ? "Exit fullscreen" : "Fullscreen"}
                  >
                    {isFullscreen ? <Minimize /> : <Maximize />}
                  </button>
                </div>
              </div>
            </div>
          </div>
          {captionNotice && (
            <p className="watch-subtitle-info caption-notice" role="status">{captionNotice}</p>
          )}
        </section>
      </main>
    </div>
  );
}
