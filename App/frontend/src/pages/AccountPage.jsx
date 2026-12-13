import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import AuthField from "../components/auth/AuthField";
import AuthLayout from "../components/auth/AuthLayout";
import "../styles/auth.css";

function getError(data, fallback) {
  const value = data?.name ?? data?.email ?? data?.detail;
  return Array.isArray(value) ? value[0] : value || fallback;
}

export default function AccountPage() {
  const navigate = useNavigate();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [savedName, setSavedName] = useState("");
  const [savedEmail, setSavedEmail] = useState("");
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);
  const [isLoggingOut, setIsLoggingOut] = useState(false);

  useEffect(() => {
    fetch("/api/account/", { credentials: "same-origin" })
      .then(async (response) => {
        const data = await response.json();
        if (!response.ok) throw new Error(getError(data, "Could not load account."));
        return data;
      })
      .then((data) => {
        setName(data.name);
        setEmail(data.email);
        setSavedName(data.name);
        setSavedEmail(data.email);
      })
      .catch((requestError) => setError(requestError.message))
      .finally(() => setIsLoading(false));
  }, []);

  useEffect(() => {
    if (!success) return;

    const timeoutId = window.setTimeout(() => setSuccess(""), 5000);
    return () => window.clearTimeout(timeoutId);
  }, [success]);

  const hasChanges = name.trim() !== savedName || email.trim() !== savedEmail;

  async function getCsrfToken() {
    const response = await fetch("/api/csrf/", { credentials: "same-origin" });
    if (!response.ok) throw new Error("Could not get CSRF token.");
    const data = await response.json();
    return data.csrfToken;
  }

  async function handleSave(event) {
    event.preventDefault();
    setError("");
    setSuccess("");
    setIsSaving(true);

    try {
      const csrfToken = await getCsrfToken();
      const response = await fetch("/api/account/", {
        method: "PATCH",
        credentials: "same-origin",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken,
        },
        body: JSON.stringify({ name: name.trim(), email: email.trim() }),
      });
      const data = await response.json();

      if (!response.ok) throw new Error(getError(data, "Could not save changes."));
      setName(data.name);
      setEmail(data.email);
      setSavedName(data.name);
      setSavedEmail(data.email);
      setSuccess("Account updated.");
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setIsSaving(false);
    }
  }

  async function handleDelete() {
    const confirmed = window.confirm(
      "Delete your account and remove its videos and subtitles from your library?",
    );
    if (!confirmed) return;

    setError("");
    setIsDeleting(true);

    try {
      const csrfToken = await getCsrfToken();
      const response = await fetch("/api/account/", {
        method: "DELETE",
        credentials: "same-origin",
        headers: { "X-CSRFToken": csrfToken },
      });

      if (!response.ok) {
        const data = await response.json();
        throw new Error(getError(data, "Could not delete account."));
      }

      navigate("/login", { replace: true });
    } catch (requestError) {
      setError(requestError.message);
      setIsDeleting(false);
    }
  }

  async function handleLogout() {
    setError("");
    setSuccess("");
    setIsLoggingOut(true);

    try {
      const csrfToken = await getCsrfToken();
      const response = await fetch("/api/logout/", {
        method: "POST",
        credentials: "same-origin",
        headers: { "X-CSRFToken": csrfToken },
      });

      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        throw new Error(getError(data, "Could not sign out."));
      }

      navigate("/login", { replace: true });
    } catch (requestError) {
      setError(requestError.message);
      setIsLoggingOut(false);
    }
  }

  return (
    <AuthLayout
      title="Your account"
      description="Update your account details."
    >
      <form className="auth-form" onSubmit={handleSave}>
        <AuthField id="name" label="Name">
          <input
            id="name"
            value={name}
            onChange={(event) => setName(event.target.value)}
            required
            disabled={isLoading || isSaving || isDeleting || isLoggingOut}
          />
        </AuthField>

        <AuthField id="email" label="Email">
          <input
            id="email"
            type="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            required
            disabled={isLoading || isSaving || isDeleting || isLoggingOut}
          />
        </AuthField>

        {error && <p className="auth-error" role="alert">{error}</p>}
        {success && <p className="auth-success-message" role="status">{success}</p>}

        <button
          type="submit"
          className="auth-button"
          disabled={!hasChanges || isLoading || isSaving || isDeleting || isLoggingOut}
        >
          {isSaving ? "Saving..." : "Save changes"}
        </button>

        <Link className="account-back-link" to="/upload">
          ← Go back
        </Link>

        <button
          type="button"
          className="account-logout-button"
          onClick={handleLogout}
          disabled={isLoading || isSaving || isDeleting || isLoggingOut}
        >
          {isLoggingOut ? "Signing out..." : "Sign out"}
        </button>

        <button
          type="button"
          className="account-delete-button"
          onClick={handleDelete}
          disabled={isLoading || isSaving || isDeleting || isLoggingOut}
        >
          {isDeleting ? "Deleting..." : "Delete account"}
        </button>
      </form>
    </AuthLayout>
  );
}
