
import { useState } from "react";
import { PanelLeftClose, PanelLeftOpen, Library, RefreshCw } from "lucide-react";
import LibraryTile from "./LibraryTile";
import { useNavigate } from "react-router-dom";

export default function Sidebar({
  videos = [],
  onClickDelete,
  onRename,
  onRefresh,
  isRefreshing = false,
  userName = "",
}) {
  const [expanded, setExpanded] = useState(true);
  const navigate = useNavigate();

  return (
    <aside className={`sidebar ${expanded ? "expanded" : "collapsed"}`}>
      <div className="sidebar-top">
        <button
          className="sidebar-toggle"
          onClick={() => setExpanded(!expanded)}
          aria-label="Toggle sidebar"
        >
          {expanded ? (
            <PanelLeftClose size={20} />
          ) : (
            <PanelLeftOpen size={20} />
          )}
        </button>
      </div>

      {expanded && (
        <div className="sidebar-content">
          <div className="library-header">
            <div className="library-heading">
              <Library size={17} />
              <span>Library</span>
            </div>
            <button
              type="button"
              className="icon-button"
              aria-label="Reload Library"
              aria-busy={isRefreshing}
              onClick={onRefresh}
              disabled={isRefreshing}
            >
              <RefreshCw size={17} />
            </button>
          </div>

          <div className="library-list">
            {videos.map((video) => (
              <LibraryTile
                key={video.subtitleId}
                videoId={video.videoId}
                title={video.title}
                mediaStatus={video.mediaStatus}
                subtitleId={video.subtitleId}
                language={video.language}
                level={video.level}
                status={video.status}
                error={video.error}
                progress={video.progress}
                onClickDelete={onClickDelete}
                onRename={onRename}
              />
            ))}
          </div>
        </div>
      )}

      {expanded && (
        <div className="sidebar-bottom">
          <button
            type="button"
            className="sidebar-user"
            onClick={() => navigate("/account")}
            >
            <div className="user-avatar">{userName.charAt(0)}</div>
            <div className="user-info">
              <span className="user-name">{userName}</span>
            </div>
          </button>
        </div>
      )}
    </aside>
  );
}
