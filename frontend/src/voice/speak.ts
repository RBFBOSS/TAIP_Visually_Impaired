export function speak(text: string) {
  window.speechSynthesis.cancel();
  for (const part of text.match(/[^.!?]+[.!?]*/g) ?? []) {
    window.speechSynthesis.speak(new SpeechSynthesisUtterance(part));
  }
}