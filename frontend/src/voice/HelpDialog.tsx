import { useEffect, useRef } from "react";
import { speak } from "./speak";

export function HelpDialog({ commands }: { commands: string[] }) {
  const ref = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const open = () => {
      ref.current?.showModal();
      // "stop reading" is left out, or the mic would hear it and stop
      const spoken = commands.filter(
        (c) => c !== "stop reading" && c !== "close help",
      );
      speak(`Available commands. ${spoken.join(". ")}. Press Escape to close.`);
    };
    const close = () => ref.current?.close();
    window.addEventListener("evis:help", open);
    window.addEventListener("evis:close-help", close);
    return () => {
      window.removeEventListener("evis:help", open);
      window.removeEventListener("evis:close-help", close);
    };
  }, [commands]);

  return (
    <dialog
      id="voice-help"
      ref={ref}
      aria-labelledby="voice-help-title"
      onClose={() => window.speechSynthesis.cancel()}
    >
      <h2 id="voice-help-title">Voice commands</h2>
      <ul>
        {commands.map((c) => (
          <li key={c}>{c}</li>
        ))}
      </ul>
      <button
        type="button"
        className="button button--secondary"
        onClick={() => ref.current?.close()}
      >
        Close
      </button>
    </dialog>
  );
}
