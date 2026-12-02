
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import AuthField from "../components/auth/AuthField";
import AuthLayout from "../components/auth/AuthLayout";
import "../styles/auth.css";

export default function LoginPage() {
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setIsSubmitting(true);

    try {
      const csrfResponse = await fetch("/api/csrf/", { credentials: "same-origin" });
      if (!csrfResponse.ok) {
        throw new Error(`Could not prepare sign in (${csrfResponse.status}).`);
      }
      const { csrfToken } = await csrfResponse.json();

      const response = await fetch("/api/login/", {
        method: "POST",
        credentials: "same-origin",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken,
        },
        body: JSON.stringify({ email: email.trim(), password }),
      });
      const data = await response.json();

      if (!response.ok) {
        const message = ["email", "password", "detail"]
          .map((field) => data[field])
          .find((value) => typeof value === "string" || (Array.isArray(value) && value.length));
        throw new Error(Array.isArray(message) ? message[0] : message || `Sign in failed (${response.status}).`);
      }

      navigate("/upload", { replace: true });
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Sign in failed.");
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <AuthLayout
      title="Sign In"
      footer={<>Don't have an account? <a href="/register">Create account</a></>}
    >
      <form onSubmit={handleSubmit} className="auth-form">
        <AuthField id="email" label="Email address">
          <input
            id="email"
            type="email"
            placeholder="name@example.com"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
          />
        </AuthField>

        <AuthField
          id="password"
          label="Password"
          aside={<a href="/forgot-password">Forgot password?</a>}
        >
          <div className="password-input">
            <input
              id="password"
              type={showPassword ? "text" : "password"}
              placeholder="Enter your password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />

            <button
              type="button"
              className="password-toggle"
              onClick={() => setShowPassword(!showPassword)}
            >
              {showPassword ? "Hide" : "Show"}
            </button>
          </div>
        </AuthField>

        {error && <p className="auth-error">{error}</p>}

        <button type="submit" className="auth-button" disabled={isSubmitting}>
          {isSubmitting ? "Signing in..." : "Sign in"}
        </button>
      </form>
    </AuthLayout>
  );
}
