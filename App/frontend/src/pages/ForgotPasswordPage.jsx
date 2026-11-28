
import { useState } from "react";
import AuthField from "../components/auth/AuthField";
import AuthLayout from "../components/auth/AuthLayout";
import "../styles/auth.css";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);

  function handleSubmit(e) {
    e.preventDefault();

    // TODO: connect to password reset API
    console.log({ email });
    setSent(true);
  }

  return (
    <AuthLayout
      title={!sent ? "Forgot password?" : undefined}
      description={
        !sent
          ? "Enter your email address and we'll send you instructions to reset your password."
          : undefined
      }
      footer={<a href="/login">← Back to sign in</a>}
    >
      {!sent ? (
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

          <button type="submit" className="auth-button">
            Send reset link
          </button>
        </form>
      ) : (
        <div className="auth-success">
          <div className="success-icon">✓</div>
          <h1>Check your email</h1>
          <p>
            If an account exists for {email}, we've sent
            instructions to reset your password.
          </p>
          <button
            className="auth-button"
            onClick={() => setSent(false)}
          >
            Try another email
          </button>
        </div>
      )}
    </AuthLayout>
  );
}
