import { useEffect, useRef } from "react";
import { useLocation } from "react-router";
import { RATINGS } from "../utils/quizUtils";
import { speak } from "../voice/speak";
import type { useQuizSession } from "./useQuizSession";

export function useQuizVoice(
  heading: string,
  {
    lesson,
    run,
    shown,
    result,
    reviewed,
    skipped,
    startQuiz,
    continueQuiz,
    revealAnswer,
    rateCard,
    skipCard,
    endQuiz,
  }: ReturnType<typeof useQuizSession>,
) {
  const cardId = shown?.card.flashcard_id;
  const { state } = useLocation();
  const voice = useRef(Boolean(state?.readIntro));

  useEffect(() => {
    if (!state?.readIntro || !lesson) return;
    const s = lesson.stats;
    speak(
      `${heading}. ${s.total_cards} flashcards. ${s.due_cards} due now and ${s.new_cards} not studied yet. ` +
        (lesson.openQuiz ? "You have an unfinished quiz. " : "") +
        "Say start quiz when you are ready.",
    );
  }, [heading, lesson, state?.readIntro]);

  useEffect(() => {
    if (voice.current && shown) speak(shown.card.question);
  }, [cardId, shown]);

  useEffect(() => {
    if (voice.current && result)
      speak(
        `Quiz ${result}. You reviewed ${reviewed} cards and skipped ${skipped}.`,
      );
  }, [result, reviewed, skipped]);

  useEffect(() => () => window.speechSynthesis.cancel(), []);

  useEffect(() => {
    function onQuiz(event: Event) {
      const action = (event as CustomEvent<string>).detail;
      const time = { timeStamp: event.timeStamp };
      const rating = RATINGS.find((r) => r.value === action.toUpperCase());
      voice.current = true;

      if (action === "start") {
        if (!run && lesson?.openQuiz) continueQuiz();
        else if (!run || result) startQuiz();
      } else if (result) return;
      else if (action === "answer" && shown) {
        revealAnswer(time);
        speak(shown.card.answer);
      } else if (action === "skip") skipCard(time);
      else if (action === "end" && run) endQuiz();
      else if (rating) rateCard(rating.value, event.timeStamp);
    }
    window.addEventListener("evis:card", onQuiz);
    return () => window.removeEventListener("evis:card", onQuiz);
  });
}
