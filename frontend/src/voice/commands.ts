const setTheme = (detail: "light" | "dark") =>
  window.dispatchEvent(new CustomEvent("evis:set-theme", { detail }));

const stepTextSize = (detail: 1 | -1) =>
  window.dispatchEvent(new CustomEvent("evis:step-text-size", { detail }));

const card = (detail: string) =>
  window.dispatchEvent(new CustomEvent("evis:card", { detail }));

const COMMANDS: Record<string, () => void> = {
  "light mode": () => setTheme("light"),
  "dark mode": () => setTheme("dark"),
  "zoom in": () => stepTextSize(1),
  "zoom out": () => stepTextSize(-1),
  "read summary": () => window.dispatchEvent(new Event("evis:read-summary")),
  "stop reading": () => window.speechSynthesis.cancel(),
  "open flashcards": () =>
    window.dispatchEvent(new Event("evis:open-flashcards")),
  "read flashcard": () => card("read"),
  "show answer": () => card("answer"),
  next: () => card("next"),
  previous: () => card("previous"),
  "stop session": () => card("stop"),
  "open pdf": () => window.dispatchEvent(new Event("evis:open-pdf")),
  help: () => window.dispatchEvent(new Event("evis:help")),
  "close help": () => window.dispatchEvent(new Event("evis:close-help")),
  "open quiz": () => window.dispatchEvent(new Event("evis:open-quiz")),
  "start quiz": () => card("start"),
  skip: () => card("skip"),
  "end quiz": () => card("end"),
  again: () => card("again"),
  hard: () => card("hard"),
  good: () => card("good"),
  easy: () => card("easy"),
};

export const COMMAND_LIST = Object.keys(COMMANDS);

export function runCommand(transcript: string) {
  const phrase = transcript
    .toLowerCase()
    .replace(/[^a-z ]/g, "")
    .trim();
  const key = phrase.replace("flash card", "flashcard");
  if (
    document.querySelector("#voice-help[open]") &&
    key !== "close help" &&
    key !== "stop reading"
  )
    return;
  COMMANDS[key]?.();
}
