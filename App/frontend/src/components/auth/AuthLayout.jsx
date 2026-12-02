
export default function AuthLayout({ title, description, footer, children }) {
  return (
    <div className="auth-page">
      <div className="auth-card">

        {(title || description) && (
          <div className="auth-heading">
            {title && <h1>{title}</h1>}
            {description && <p>{description}</p>}
          </div>
        )}

        {children}

        {footer && <div className="auth-footer">{footer}</div>}
      </div>

      <div className="auth-bottom">Learn languages in a fun way!</div>
    </div>
  );
}
