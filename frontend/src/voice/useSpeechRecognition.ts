import { useCallback, useEffect, useRef, useState } from "react";

interface Options {
  lang?: string;
  onResult: (transcript: string) => void;
}

const getRecognition = () =>
  typeof window === "undefined"
    ? undefined
    : (window.SpeechRecognition ?? window.webkitSpeechRecognition);

// Errors after which restarting is pointless
const FATAL = [
  "not-allowed",
  "service-not-allowed",
  "audio-capture",
  "network",
  "language-not-supported",
];

export function useSpeechRecognition({ lang = "en-US", onResult }: Options) {
  const [isListening, setIsListening] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const recognitionRef = useRef<SpeechRecognition | null>(null);
  const onResultRef = useRef(onResult);

  useEffect(() => {
    onResultRef.current = onResult;
  }, [onResult]);

  const stop = useCallback(() => {
    const recognition = recognitionRef.current;
    recognitionRef.current = null;
    recognition?.abort();
    setIsListening(false);
  }, []);

  const start = useCallback(() => {
    const Recognition = getRecognition();
    if (!Recognition || recognitionRef.current) return;

    const recognition = new Recognition();
    recognition.lang = lang;
    recognition.continuous = true;
    recognition.interimResults = true;

    recognition.onresult = (event) => {
      if (recognitionRef.current !== recognition) return;
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const result = event.results[i];
        if (result[0].transcript.toLowerCase().includes("stop reading")) {
          window.speechSynthesis.cancel();
        }
        if (result.isFinal) onResultRef.current(result[0].transcript.trim());
      }
    };

    recognition.onerror = (event) => {
      if (
        recognitionRef.current !== recognition ||
        !FATAL.includes(event.error)
      )
        return;
      setError(event.error);
      stop();
    };

    // The browser ends sessions after silence, so restart until stop() is called
    recognition.onend = () => {
      if (recognitionRef.current !== recognition) return;
      try {
        recognition.start();
      } catch {
        stop();
      }
    };

    setError(null);
    recognitionRef.current = recognition;
    try {
      recognition.start();
      setIsListening(true);
    } catch {
      setError("start-failed");
      stop();
    }
  }, [lang, stop]);

  // Stop on unmount or language change
  useEffect(() => stop, [lang, stop]);

  return {
    isSupported: Boolean(getRecognition()),
    isListening,
    error,
    start,
    stop,
  };
}
