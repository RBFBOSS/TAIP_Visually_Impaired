import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import {
  fetchLessonDocument,
  fetchLessonFlashcards,
  type FlashcardResponse,
} from "../../api/lessons";
import { usePageTitle } from "../../hooks/usePageTitle";
import { useRouteFocus } from "../../hooks/useRouteFocus";
import { speak } from "../../voice/speak";
import "./FlashcardsPage.css";

function pickCards(cards: FlashcardResponse[], pageCount: number | null) {
  const approved = cards.filter((card) => card.status === "APPROVED");
  const recommended = pageCount != null ? pageCount * 2 : null;
  const needsDrafts =
    approved.length === 0 ||
    (recommended != null && approved.length < recommended);
  const visible = needsDrafts
    ? cards.filter((card) => (card.status ?? "DRAFT") !== "REJECTED")
    : approved;

  let warning: string | null = null;
  if (visible.length > 0 && approved.length === 0) {
    warning = "These flashcards have not been validated yet.";
  } else if (visible.length > 0 && needsDrafts) {
    warning = `Only ${approved.length} flashcards are validated; ${recommended} are recommended. Unvalidated cards are included.`;
  }
  return { visible, warning };
}

function FlashcardsDeck({ documentId }: { documentId: string }) {
  const navigate = useNavigate();

  const [cards, setCards] = useState<FlashcardResponse[]>([]);
  const [warning, setWarning] = useState<string | null>(null);
  const [index, setIndex] = useState(0);
  const [showAnswer, setShowAnswer] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const questionRef = useRef<HTMLHeadingElement>(null);
  const answerRef = useRef<HTMLDivElement>(null);
  const moved = useRef(false); // keeps initial focus on the page heading

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;

    Promise.all([
      fetchLessonDocument(documentId, signal),
      fetchLessonFlashcards(documentId, signal),
    ])
      .then(([doc, list]) => {
        if (signal.aborted) return;
        const picked = pickCards(list, doc.page_count ?? null);
        setCards(picked.visible);
        setWarning(picked.warning);
        setLoading(false);
        if (picked.visible[0]) speak(picked.visible[0].question);
      })
      .catch((err: unknown) => {
        if (signal.aborted) return;
        setError(
          err instanceof Error ? err.message : "Failed to load flashcards.",
        );
        setLoading(false);
      });

    return () => controller.abort();
  }, [documentId]);

  // Move focus so screen readers announce the new content.
  useEffect(() => {
    if (!moved.current) return;
    if (showAnswer) answerRef.current?.focus();
    else questionRef.current?.focus();
  }, [index, showAnswer]);

  const goTo = (next: number) => {
    window.speechSynthesis.cancel();
    moved.current = true;
    setIndex(next);
    setShowAnswer(false);
  };

  const stop = () => navigate(`/studyroom/${documentId}`);

  const card = cards[index];
  const finished = cards.length > 0 && index >= cards.length;

  useEffect(() => {
    function onCard(event: Event) {
      const action = (event as CustomEvent<string>).detail;
      if (action === "stop") stop();
      else if (action === "previous" && index > 0) {
        goTo(index - 1);
        speak(cards[index - 1].question);
      } else if (action === "next" && card) {
        goTo(index + 1);
        if (cards[index + 1]) speak(cards[index + 1].question);
      } else if (action === "read" && card) speak(card.question);
      else if (action === "answer" && card) {
        moved.current = true;
        setShowAnswer(true);
        speak(card.answer);
      }
    }
    window.addEventListener("evis:card", onCard);
    return () => window.removeEventListener("evis:card", onCard);
  });

  // Stop reading when the card changes or the session closes
  useEffect(() => () => window.speechSynthesis.cancel(), []);

  return (
    <main
      id="main-content"
      className="container quiz-page flashcards"
      tabIndex={-1}
    >
      <h1 id="flashcards-heading" tabIndex={-1}>
        Flashcards
      </h1>

      {loading && <p role="status">Loading flashcards…</p>}
      {error && (
        <div className="error-summary" role="alert">
          <p className="error-message">{error}</p>
        </div>
      )}

      {!loading && !error && cards.length === 0 && (
        <p>No flashcards are available for this lesson yet.</p>
      )}

      {!loading && !error && card && (
        <>
          {warning && (
            <div className="warning-banner">
              <p>{warning}</p>
            </div>
          )}
          <div className="card">
            <h2 ref={questionRef} tabIndex={-1} className="card__question">
              <span className="card__position">
                Card {index + 1} of {cards.length}
                {card.status === "APPROVED" ? "" : " (unvalidated)"}
              </span>
              {card.question}
            </h2>

            {showAnswer && (
              <div ref={answerRef} tabIndex={-1} className="card__answer">
                <p className="card__label">Answer</p>
                <p className="card__answer-text">{card.answer}</p>
              </div>
            )}
          </div>

          <div className="button-group button-group--stacked">
            {!showAnswer && (
              <button
                type="button"
                className="button button--primary"
                onClick={() => {
                  moved.current = true;
                  setShowAnswer(true);
                }}
              >
                Show answer
              </button>
            )}
            <button
              type="button"
              className={`button ${showAnswer ? "button--primary" : "button--secondary"}`}
              onClick={() => goTo(index + 1)}
            >
              {index + 1 === cards.length ? "Finish" : "Next card"}
            </button>
            {index > 0 && (
              <button
                type="button"
                className="button button--secondary"
                onClick={() => goTo(index - 1)}
              >
                Previous card
              </button>
            )}
            <button
              type="button"
              className="button button--secondary"
              onClick={stop}
            >
              Stop session
            </button>
          </div>
        </>
      )}

      {!loading && !error && finished && (
        <div className="card">
          <h2 ref={questionRef} tabIndex={-1}>
            You reviewed all {cards.length} cards
          </h2>
          <div className="button-group button-group--stacked">
            <button
              type="button"
              className="button button--primary"
              onClick={() => goTo(0)}
            >
              Start again
            </button>
            <button
              type="button"
              className="button button--secondary"
              onClick={stop}
            >
              Back to lesson
            </button>
          </div>
        </div>
      )}

      {!card && !finished && (
        <p>
          <Link to={`/studyroom/${documentId}`}>Back to lesson</Link>
        </p>
      )}
    </main>
  );
}

export default function FlashcardsPage() {
  const { documentId } = useParams<{ documentId: string }>();

  usePageTitle("Flashcards – EVIS");
  useRouteFocus("flashcards-heading");

  if (!documentId) {
    return (
      <main
        id="main-content"
        className="container quiz-page flashcards"
        tabIndex={-1}
      >
        <h1 id="flashcards-heading" tabIndex={-1}>
          Flashcards
        </h1>
        <p>Missing lesson ID.</p>
      </main>
    );
  }

  return <FlashcardsDeck key={documentId} documentId={documentId} />;
}
