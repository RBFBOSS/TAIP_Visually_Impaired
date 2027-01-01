import { useLocation, useParams } from "react-router";
import { LessonQuiz } from "../../components/student/quiz/LessonQuiz";

export default function QuizPage() {
  const { documentId = "" } = useParams<{ documentId: string }>();
  const { state } = useLocation();
  const initialTitle =
    typeof state?.lessonTitle === "string" ? state.lessonTitle : "";
  return (
    <LessonQuiz
      key={documentId}
      documentId={documentId}
      initialTitle={initialTitle}
    />
  );
}
