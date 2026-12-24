const messages = {
  loading: "Loading pageviews…",
  unpublished: "No dataset has been published yet.",
  empty: "No topics match this view.",
  error: "Could not load pageviews.",
};
export default function StatePanel({
  kind,
  message,
  retry,
}: {
  kind: keyof typeof messages;
  message?: string;
  retry?: () => void;
}) {
  return (
    <div className="panel state" role={kind === "error" ? "alert" : "status"}>
      <svg
        aria-hidden="true"
        width="36"
        height="36"
        viewBox="0 0 32 32"
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
      >
        <path d="M3 3v25h26M9 23V12m7 11V5m7 18v-9" />
      </svg>
      <div>
        <strong>{messages[kind]}</strong>
        {kind === "unpublished" && <p>Rankings will appear after the first data release.</p>}
        {message && <p>{message}</p>}
      </div>
      {kind === "error" && retry && (
        <button className="btn" onClick={retry}>
          Retry
        </button>
      )}
    </div>
  );
}
