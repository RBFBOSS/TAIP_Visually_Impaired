export function QuizProgressBar({
  total,
  reviewed,
  skipped,
  left,
}: {
  total: number;
  reviewed: number;
  skipped: number;
  left: number;
}) {
  return (
    <div className="quiz-progress">
      <ul
        className="quiz-progress__counts"
        role="list"
        aria-label="Quiz progress"
      >
        <li>
          Reviewed <strong>{reviewed}</strong>
        </li>
        <li>
          Skipped <strong>{skipped}</strong>
        </li>
        <li>
          Left <strong>{left}</strong>
        </li>
      </ul>
      <div className="quiz-progress__track" aria-hidden="true">
        <span
          style={{
            width: `${total ? (1 - left / total) * 100 : 0}%`,
          }}
        />
      </div>
    </div>
  );
}
