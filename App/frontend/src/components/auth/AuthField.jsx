
export default function AuthField({ id, label, aside, children }) {
  return (
    <div className="form-group">
      {label &&
        (aside ? (
          <div className="label-row">
            <label htmlFor={id}>{label}</label>
            {aside}
          </div>
        ) : (
          <label htmlFor={id}>{label}</label>
        ))}
      {children}
    </div>
  );
}
