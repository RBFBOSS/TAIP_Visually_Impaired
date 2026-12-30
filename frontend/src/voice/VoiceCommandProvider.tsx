import { useSpeechRecognition } from "./useSpeechRecognition";
import { VoiceButton } from "./VoiceButton";
import { useEffect } from "react";
import { COMMAND_LIST, runCommand } from "./commands";
import { HelpDialog } from "./HelpDialog";

export function VoiceCommandProvider() {
  const { start, stop, ...state } = useSpeechRecognition({
    onResult: runCommand,
  });

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") window.speechSynthesis.cancel();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  return (
    <>
      <VoiceButton {...state} onStart={start} onStop={stop} />
      <HelpDialog commands={COMMAND_LIST} />
    </>
  );
}
