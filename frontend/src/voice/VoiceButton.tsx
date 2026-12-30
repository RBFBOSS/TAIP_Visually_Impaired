import { useEffect, type CSSProperties } from "react";

interface Props {
  isSupported: boolean;
  isListening: boolean;
  error: string | null;
  onStart: () => void;
  onStop: () => void;
}

// Feather-style inline SVGs (mic / mic-off) so no extra package is required
function MicIcon({ active }: { active: boolean }) {
  if (active) {
    return (
      <svg
        width="24"
        height="24"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="2.5"
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden="true"
      >
        <line x1="1" y1="1" x2="23" y2="23" />
        <path d="M9 9v3a3 3 0 0 0 5.12 2.12M15 9.34V4a3 3 0 0 0-5.94-.6" />
        <path d="M17 16.95A7 7 0 0 1 5 12v-2m14 0v2a7 7 0 0 1-.11 1.23" />
        <line x1="12" y1="19" x2="12" y2="23" />
        <line x1="8" y1="23" x2="16" y2="23" />
      </svg>
    );
  }

  return (
    <svg
      width="24"
      height="24"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z" />
      <path d="M19 10v2a7 7 0 0 1-14 0v-2" />
      <line x1="12" y1="19" x2="12" y2="23" />
      <line x1="8" y1="23" x2="16" y2="23" />
    </svg>
  );
}

const styles: Record<string, CSSProperties> = {
  container: {
    display: "flex",
    flexDirection: "column",
    alignItems: "stretch",
    gap: "12px",
    maxWidth: "420px",
    fontFamily: "system-ui, -apple-system, sans-serif",
    margin: "1em",
  },
  button: {
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    gap: "12px",
    minHeight: "64px",
    padding: "16px 24px",
    fontSize: "1.25rem",
    fontWeight: 700,
    letterSpacing: "0.02em",
    color: "#000000",
    backgroundColor: "#ffe600",
    border: "4px solid #ffffff",
    borderRadius: "12px",
    cursor: "pointer",
  },
  buttonListening: {
    color: "#ffffff",
    backgroundColor: "#000000",
    border: "4px dashed #ffe600",
  },
  hint: {
    margin: 0,
    fontSize: "1rem",
    fontWeight: 600,
    color: "#ffffff",
    backgroundColor: "#111111",
    padding: "10px 14px",
    border: "2px solid #ffffff",
    borderRadius: "8px",
  },
  unsupported: {
    margin: 0,
    padding: "16px",
    fontSize: "1.125rem",
    fontWeight: 700,
    color: "#ffffff",
    backgroundColor: "#000000",
    border: "3px solid #ffe600",
    borderRadius: "10px",
  },
  error: {
    margin: 0,
    padding: "14px 16px",
    fontSize: "1.125rem",
    fontWeight: 700,
    color: "#ffe600",
    backgroundColor: "#2b0000",
    border: "3px solid #ff4d4d",
    borderRadius: "10px",
  },
};

export function VoiceButton({
  isSupported,
  isListening,
  error,
  onStart,
  onStop,
}: Props) {
  const toggle = isListening ? onStop : onStart;

  // Alt+Shift+V toggles listening
  useEffect(() => {
    if (!isSupported) return;
    const handleKey = (event: KeyboardEvent) => {
      if (
        event.altKey &&
        event.shiftKey &&
        event.code === "KeyV" &&
        !event.repeat
      ) {
        event.preventDefault();
        toggle();
      }
    };
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [isSupported, toggle]);

  if (!isSupported) {
    return (
      <p role="status" style={styles.unsupported}>
        Voice commands are not supported in this browser.
      </p>
    );
  }

  return (
    <div style={styles.container}>
      <button
        type="button"
        onClick={toggle}
        aria-pressed={isListening}
        aria-keyshortcuts="Alt+Shift+V"
        aria-label={
          isListening
            ? "Stop listening for voice commands"
            : "Start listening for voice commands"
        }
        style={{
          ...styles.button,
          ...(isListening ? styles.buttonListening : {}),
        }}
      >
        <MicIcon active={isListening} />
        <span>{isListening ? "Stop listening" : "Voice commands"}</span>
      </button>

      <p aria-live="polite" style={styles.hint}>
        {isListening
          ? "Listening now. Shortcut: Alt + Shift + V"
          : "Shortcut: Alt + Shift + V"}
      </p>

      {error && (
        <p role="alert" style={styles.error}>
          {error === "not-allowed"
            ? "Microphone access was denied. Enable it in browser settings."
            : `Voice recognition failed: ${error}`}
        </p>
      )}
    </div>
  );
}
