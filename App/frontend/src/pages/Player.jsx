import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  ArrowLeft, Play, Pause, SkipBack, SkipForward,
  Settings, Maximize, Minimize, Volume2
} from "lucide-react";
import VideoSettings from "../components/VideoSettings";
import "../styles/watch.css";

export default function WatchPage() {
  const { videoId, subtitleId } = useParams();
  const navigate = useNavigate();

  const videoRef = useRef(null);
  const controlsTimeoutRef = useRef(null);

  const [video, setVideo] = useState(null);
  const [subtitle, setSubtitle] = useState(null);
  const [videos, setVideos] = useState([]);
  const [userName, setUserName] = useState("");

  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  const [isPlaying, setIsPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [volume, setVolume] = useState(1);

  const [settingsOpen, setSettingsOpen] = useState(false);
  const [playbackRate, setPlaybackRate] = useState(1);
  const [subtitleSize, setSubtitleSize] = useState(100);
  const [subtitlesVisible, setSubtitlesVisible] = useState(true);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [controlsVisible, setControlsVisible] = useState(true);

  // Fetch library and select video/subtitles based on URL IDs
  useEffect(() => {
    async function fetchVideo() {
      try {
        setLoading(true);
        setError("");

        const response = await fetch("/api/library/", {
          credentials: "same-origin",
        });

        if (!response.ok) {
          throw new Error("Could not load video library.");
        }

        const data = await response.json();

        if (!Array.isArray(data)) {
          throw new Error("Invalid library data.");
        }

        setVideos(data);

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
        setError(err instanceof Error ? err.message : "Something went wrong.");
      } finally {
        setLoading(false);
      }
    }

    fetchVideo();
  }, [videoId, subtitleId]);

  // Get username
  useEffect(() => {
    fetch("/api/user_data/", { credentials: "same-origin" })
      .then((response) => {
        if (!response.ok) throw new Error("Failed to fetch user information");
        return response.json();
      })
      .then((data) => setUserName(data.name))
      .catch(() => {});
  }, []);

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

  const handleSubtitleToggle = () => {
    const player = videoRef.current;
    if (!player) return;

    const track = player.textTracks?.[0];

    if (track) {
      const nextState = !subtitlesVisible;
      track.mode = nextState ? "showing" : "hidden";
      setSubtitlesVisible(nextState);
    } else {
      setSubtitlesVisible((current) => !current);
    }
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
    }, 5000);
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
        }, 5000);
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

  // Reset player settings when loading another video
  useEffect(() => {
    setPlaybackRate(1);
    setSubtitleSize(100);
    setSubtitlesVisible(true);
    setSettingsOpen(false);
    setCurrentTime(0);
    setIsPlaying(false);
  }, [videoId, subtitleId]);

  // Keyboard shortcuts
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
          <button className="watch-back" onClick={() => navigate(-1)}>
            <ArrowLeft size={30} />
          </button>
          <div className="watch-message watch-error">{error}</div>
        </main>
      </div>
    );
  }

  // Adapt this to your backend's actual subtitle field
  const subtitleUrl =
    subtitle.file_url ??
    subtitle.subtitle_url ??
    subtitle.url ??
    null;

  const videoUrl = `/api/videos/${encodeURIComponent(videoId)}/stream/`;
  const timelineDuration = Number.isFinite(duration) && duration > 0 ? duration : 0;
  const timelinePosition = Number.isFinite(currentTime)
    ? Math.min(currentTime, timelineDuration)
    : 0;

  return (
    <div className="watch-page">

      <main className="watch-main">
        <header className="watch-header">
          <button
            className="watch-back"
            onClick={() => navigate(-1)}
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
              onTimeUpdate={() => setCurrentTime(videoRef.current?.currentTime ?? 0)}
              onLoadedMetadata={() => setDuration(videoRef.current?.duration ?? 0)}
              onDurationChange={() => setDuration(videoRef.current?.duration ?? 0)}
              onVolumeChange={() => setVolume(videoRef.current?.volume ?? 1)}
            >
              {subtitleUrl && (
                <track
                  key={subtitleUrl}
                  kind="subtitles"
                  src={subtitleUrl}
                  srcLang={subtitle.language}
                  label={`${subtitle.language} - ${subtitle.language_level}`}
                  default
                />
              )}
              Your browser does not support video playback.
            </video>

            {subtitleUrl && (
              <style>
                {`
                  .video-player::cue {
                    font-size: ${subtitleSize}%;
                  }
                `}
              </style>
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
                  />

                  <span className="video-time">
                    {formatTime(currentTime)} / {formatTime(duration)}
                  </span>
                </div>

                <div className="controls-right">
                  {subtitleUrl && (
                    <button
                      className={`subtitle-button ${subtitlesVisible ? "active" : ""}`}
                      onClick={handleSubtitleToggle}
                      aria-label="Toggle subtitles"
                    >
                      CC
                    </button>
                  )}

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
                        subtitlesVisible={subtitlesVisible}
                        onToggleSubtitles={handleSubtitleToggle}
                        subtitleUrl={subtitleUrl}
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

        </section>
      </main>
    </div>
  );
}