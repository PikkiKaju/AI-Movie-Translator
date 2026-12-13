
import { useCallback, useEffect, useState } from "react";
import { Link2, ArrowUpRight, FileVideo } from "lucide-react";
import Sidebar from "../components/Sidebar";
import "../styles/dashboard.css";

export default function UploadPage() {
  const [source, setSource] = useState("youtube");
  const [videoUrl, setVideoUrl] = useState("");
  const [supportedLanguages, setSupportedLanguages] = useState({});
  const [supportedLevels, setSupportedLevels] = useState({});
  const [language, setLanguage] = useState("");
  const [level, setLevel] = useState("");
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isRefreshingLibrary, setIsRefreshingLibrary] = useState(true);
  const [videos, setVideos] = useState([]);
  const [userName, setUserName] = useState("");

  const refreshLibrary = useCallback(async () => {
    try {
      const response = await fetch("/api/library/", { credentials: "same-origin" });
      if (!response.ok) throw new Error(`Failed to refresh library (${response.status}).`);

      const data = await response.json();
      if (!Array.isArray(data)) {
        throw new Error("The server returned invalid video options.");
      }

      const libraryItems = data.flatMap((video) =>
        (video.subtitles ?? []).map((subtitle) => ({
          videoId: video.id,
          subtitleId: subtitle.id,
          title: video.title,
          mediaStatus: video.media_status,
          language: subtitle.language,
          level: subtitle.language_level,
          status: subtitle.status,
          error: subtitle.error || video.error,
          progress: video.progress?.is_completed
            ? 100
            : video.duration > 0 && video.progress
              ? (video.progress.current_time / video.duration) * 100
              : 0,
        })),
      );
      setVideos(libraryItems);
      setError("");

      const jobsToStart = libraryItems.filter(
        (video) => video.mediaStatus === "ready" && video.status === "pending",
      );
      if (jobsToStart.length > 0) {
        const csrfResponse = await fetch("/api/csrf/", { credentials: "same-origin" });
        if (!csrfResponse.ok) throw new Error("Could not start subtitle processing.");
        const { csrfToken } = await csrfResponse.json();
        await Promise.all(jobsToStart.map(async ({ subtitleId }) => {
          const response = await fetch(`/api/subtitles/${encodeURIComponent(subtitleId)}/start/`, {
            method: "POST",
            credentials: "same-origin",
            headers: { "X-CSRFToken": csrfToken },
          });
          if (!response.ok) {
            const data = await response.json().catch(() => ({}));
            throw new Error(data.detail || "Could not start subtitle processing.");
          }
        }));
      }
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Failed to fetch videos.");
    } finally {
      setIsRefreshingLibrary(false);
    }
  }, []);

  function handleLibraryRefresh() {
    setIsRefreshingLibrary(true);
    refreshLibrary();
  }

  useEffect(() => {
    if (!error && !success) return;

    const timeoutId = window.setTimeout(() => {
      setError("");
      setSuccess("");
    }, 5000);

    return () => window.clearTimeout(timeoutId);
  }, [error, success]);

  function handleDeleteVideo(videoId) {
    setError("");
    setSuccess("");

    fetch("/api/csrf/", { credentials: "same-origin" })
      .then((response) => {
        if (!response.ok) throw new Error(`Could not get CSRF token (${response.status}).`);
        return response.json();
      })
      .then(({ csrfToken }) =>
        fetch(`/api/library/${encodeURIComponent(videoId)}/`, {
          method: "DELETE",
          credentials: "same-origin",
          headers: { "X-CSRFToken": csrfToken },
        }),
      )
      .then((response) => {
        if (!response.ok) {
          return response.json().then((data) => {
            throw new Error(data.detail || `Delete failed (${response.status}).`);
          });
        }
        setVideos((currentVideos) =>
          currentVideos.filter((video) => video.videoId !== videoId),
        );
      })
      .catch((requestError) => {
        setError(requestError instanceof Error ? requestError.message : "Could not delete video.");
      });
  }

  async function handleRenameVideo(videoId, title) {
    try {
      const csrfResponse = await fetch("/api/csrf/", { credentials: "same-origin" });
      if (!csrfResponse.ok) {
        throw new Error(`Could not get CSRF token (${csrfResponse.status}).`);
      }
      const { csrfToken } = await csrfResponse.json();
      const response = await fetch(`/api/library/${encodeURIComponent(videoId)}/`, {
        method: "PATCH",
        credentials: "same-origin",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken,
        },
        body: JSON.stringify({ title }),
      });
      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        const detail = data.detail || data.title?.[0];
        throw new Error(typeof detail === "string" ? detail : "Could not rename video.");
      }

      const data = await response.json();
      setVideos((currentVideos) =>
        currentVideos.map((video) =>
          video.videoId === videoId ? { ...video, title: data.title } : video,
        ),
      );
      setError("");
      return true;
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Could not rename video.");
      return false;
    }
  }

  async function handleSubmit(e) {
    e.preventDefault();
    const form = e.currentTarget;
    const file = form.elements.namedItem("file")?.files?.[0];
    if (source === "file" && !file) return;
    setError("");
    setSuccess("");
    setIsSubmitting(true);

    try {
      const csrfResponse = await fetch("/api/csrf/", { credentials: "same-origin" });
      if (!csrfResponse.ok) throw new Error(`Could not get CSRF token (${csrfResponse.status}).`);
      const { csrfToken } = await csrfResponse.json();
      const headers = { "X-CSRFToken": csrfToken };
      let body;
      if (source === "file") {
        body = new FormData();
        body.set("file", file);
        body.set("language", language);
        body.set("language_level", level);
      } else {
        headers["Content-Type"] = "application/json";
        body = JSON.stringify({ url: videoUrl.trim(), language, language_level: level });
      }
      const response = await fetch("/api/start_processing_video/", {
        method: "POST",
        credentials: "same-origin",
        headers,
        body,
      });
      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        throw new Error(data.detail || `Request failed (${response.status}).`);
      }
      form.reset();
      setVideoUrl("");
      setLanguage("");
      setLevel("");
      setSuccess("Video accepted. You can follow its progress in the library.");
      await refreshLibrary();
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Upload failed.");
    } finally {
      setIsSubmitting(false);
    }
  }

  useEffect(() => {
    async function getOptions() {
      const response = await fetch("/api/options/");
      if (!response.ok) throw new Error("Failed to fetch options");

      const data = await response.json();
      const languages = data.supported_languages;
      const levels = data.supported_language_levels;
      if (!languages || !levels) {
        throw new Error("The server returned invalid language options.");
      }

      setSupportedLanguages(languages);
      setSupportedLevels(levels);
    }

    getOptions().catch((requestError) => {
      setError(requestError instanceof Error ? requestError.message : "Failed to fetch options.");
    });
  }, []);

  useEffect(() => {
    const timeoutId = window.setTimeout(refreshLibrary, 0);
    return () => window.clearTimeout(timeoutId);
  }, [refreshLibrary]);

  useEffect(() => {
    const hasActiveJobs = videos.some(
      (video) =>
        video.mediaStatus !== "failed" &&
        ["pending", "processing", "ready"].includes(video.status),
    );
    if (!hasActiveJobs) return undefined;

    const timeoutId = window.setTimeout(refreshLibrary, 3000);
    return () => window.clearTimeout(timeoutId);
  }, [videos, refreshLibrary]);

  useEffect(() => {
    async function getUserName() {
      const response = await fetch("/api/user_data/");
      if (!response.ok) throw new Error("Failed to fetch user information");

      const data = await response.json();
      setUserName(data.name);
    }

    getUserName().catch((requestError) => {
      setError(requestError instanceof Error ? requestError.message : "Failed to fetch user information.");
    });
  }, []);

  return (
    <div className="dashboard">
      <Sidebar
        videos={videos}
        onClickDelete={handleDeleteVideo}
        onRename={handleRenameVideo}
        onRefresh={handleLibraryRefresh}
        isRefreshing={isRefreshingLibrary}
        userName={userName}
      />

      <main className="dashboard-main">
        <header className="dashboard-header">
          <div className="header-label">
            AI Movie Translator
          </div>
        </header>

        <section className="upload-section">
          <div className="upload-heading">
            <h1>Add new video</h1>

            <p>
              Add a YouTube link or MP4 video and choose a language level for its subtitles.
            </p>
          </div>

          {error && <p className="upload-error" role="alert">{error}</p>}
          {success && <p className="upload-success" role="status">{success}</p>}

          <form className="upload-card" onSubmit={handleSubmit}>
            <div className="form-group">
              <label htmlFor="source">Video source</label>
              <select id="source" value={source} onChange={(e) => setSource(e.target.value)}>
                <option value="youtube">YouTube link</option>
                <option value="file">MP4 file</option>
              </select>
            </div>

            {source === "youtube" ? (
              <div className="form-group" key="youtube">
                <label htmlFor="videoUrl">YouTube URL</label>
                <div className="url-input-wrapper">
                  <Link2 size={19} className="url-icon" />
                  <input
                    id="videoUrl"
                    type="url"
                    placeholder="Paste a YouTube URL here..."
                    value={videoUrl}
                    onChange={(e) => setVideoUrl(e.target.value)}
                    required
                  />
                </div>
              </div>
            ) : (
              <div className="form-group" key="file">
                <label htmlFor="videoFile">MP4 video</label>
                <div className="url-input-wrapper file-input-wrapper">
                  <FileVideo size={19} className="url-icon" />
                  <input id="videoFile" name="file" type="file" accept=".mp4,video/mp4" required />
                </div>
              </div>
            )}

            <div className="select-grid">
              <div className="form-group">
                <label htmlFor="language">Language</label>

                <select
                  id="language"
                  required
                  value={language}
                  onChange={(e) => setLanguage(e.target.value)}
                >
                  <option value="" disabled>Select a language</option>
                  {Object.entries(supportedLanguages).map(([code, name]) => (
                    <option key={code} value={code}>{name}</option>
                  ))}
                </select>
              </div>

              <div className="form-group">
                <label htmlFor="level">Language level</label>

                <select
                  id="level"
                  required
                  value={level}
                  onChange={(e) => setLevel(e.target.value)}
                >
                  <option value="" disabled>Select a level</option>
                  {Object.entries(supportedLevels).map(([code, name]) => (
                    <option key={code} value={code}>{name}</option>
                  ))}
                </select>
              </div>
            </div>

            <button type="submit" className="upload-button" disabled={isSubmitting}>
              <span>{isSubmitting ? "Starting..." : "Upload video"}</span>
              {!isSubmitting && <ArrowUpRight size={18} />}
            </button>
          </form>
        </section>
      </main>
    </div>
  );
}
