
import { useState } from "react";
import AuthField from "../components/auth/AuthField";
import AuthLayout from "../components/auth/AuthLayout";
import "../styles/auth.css";

export default function RegisterPage() {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setSuccess("");

    if (password !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }

    setIsSubmitting(true);
    try {
      const csrfResponse = await fetch("/api/csrf/", { credentials: "same-origin" });
      if (!csrfResponse.ok) {
        throw new Error(`Could not prepare registration (${csrfResponse.status}).`);
      }
      const { csrfToken } = await csrfResponse.json();

      const response = await fetch("/api/register/", {
        method: "POST",
        credentials: "same-origin",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken,
        },
        body: JSON.stringify({ name: name.trim(), email: email.trim(), password }),
      });
      const data = await response.json();

      if (!response.ok) {
        const message = ["email", "name", "password", "non_field_errors", "detail"]
          .map((field) => data[field])
          .find((value) => typeof value === "string" || (Array.isArray(value) && value.length));
        throw new Error(Array.isArray(message) ? message[0] : message || `Request failed (${response.status}).`);
      }

      setSuccess(data.detail);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Registration failed.");
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <AuthLayout
      title="Create an account"
      footer={<>Already have an account? <a href="/login">Sign in</a></>}
    >
      <form onSubmit={handleSubmit} className="auth-form">
        <AuthField id="name" label="Full name">
          <input
            id="name"
            type="text"
            placeholder="Your name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            required
          />
        </AuthField>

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

        <AuthField id="password" label="Password">
          <input
            id="password"
            type="password"
            placeholder="Password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            minLength={8}
            required
          />
        </AuthField>

        <AuthField id="confirmPassword">
          <input
            id="confirmPassword"
            type="password"
            placeholder="Repeat your password"
            value={confirmPassword}
            onChange={(e) => setConfirmPassword(e.target.value)}
            minLength={8}
            required
          />
        </AuthField>

        {error && <p className="auth-error">{error}</p>}
        {success && <p className="auth-success-message" role="status">{success}</p>}

        <button type="submit" className="auth-button" disabled={isSubmitting}>
          {isSubmitting ? "Creating account..." : "Create account"}
        </button>
      </form>
    </AuthLayout>
  );
}
