import type { ReactNode } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router";
import { useAuth } from "./auth/useAuth";
import Layout from "./components/general/Layout";
import AccountCreatedPage from "./pages/auth/AccountCreatedPage";
import CreateAccountPage from "./pages/auth/CreateAccountPage";
import DocumentsPage from "./pages/student/DocumentsPage";
import StudyRoomPage from "./pages/student/StudyRoomPage";
import LessonPage from "./pages/student/LessonPage";
import FlashcardsPage from "./pages/student/FlashcardsPage";
import QuizPage from "./pages/student/QuizPage";
import NotFoundPage from "./pages/general/NotFoundPage";
import AdminPage from "./pages/admin/AdminPage";
import SignInPage from "./pages/auth/SignInPage";
import ValidatorLayout from "./components/validator/ValidatorLayout";
import ValidatorDashboardPage from "./pages/validator/ValidatorDashboardPage";
import ValidatorDocumentPage from "./pages/validator/ValidatorDocumentPage";

function roleHome(
  role: "student" | "validator" | "admin",
  signedInDestination = "/studyroom",
): string {
  if (role === "admin") return "/admin";
  if (role === "validator") return "/validator";
  return signedInDestination;
}

/* Both guards stand down while an auth call is in flight, so they cannot
   redirect in the middle of the navigation the page is about to make. */
function RequireSignedOut({ children }: { children: ReactNode }) {
  const { session, busy } = useAuth();
  if (session !== null && !busy) {
    return <Navigate to={roleHome(session.role, "/documents")} replace />;
  }
  return <>{children}</>;
}

function RequireSignedIn({ children }: { children: ReactNode }) {
  const { session, busy } = useAuth();
  if (session === null) {
    return busy ? null : <Navigate to="/sign-in" replace />;
  }
  if (session.role === "validator") {
    return <Navigate to="/validator" replace />;
  }
  if (session.role === "admin") {
    return <Navigate to="/admin" replace />;
  }
  return <>{children}</>;
}

function RequireAdmin({ children }: { children: ReactNode }) {
  const { session } = useAuth();
  if (!session) return <Navigate to="/sign-in" replace />;
  if (session.role !== "admin")
    return <Navigate to={roleHome(session.role)} replace />;
  return <>{children}</>;
}

function RequireValidator({ children }: { children: ReactNode }) {
  const { session } = useAuth();
  if (!session) return <Navigate to="/sign-in" replace />;
  if (session.role !== "validator")
    return <Navigate to={roleHome(session.role)} replace />;
  return <>{children}</>;
}

function Home() {
  const { session } = useAuth();
  return (
    <Navigate
      to={session === null ? "/sign-in" : roleHome(session.role)}
      replace
    />
  );
}

function App() {
  const { pathname } = useLocation();
  const isValidatorRoute =
    pathname === "/validator" || pathname.startsWith("/validator/");

  const routes = (
    <Routes>
      <Route path="/" element={<Home />} />
      <Route
        path="/admin"
        element={
          <RequireAdmin>
            <AdminPage />
          </RequireAdmin>
        }
      />
      <Route
        path="/validator"
        element={
          <RequireValidator>
            <ValidatorDashboardPage />
          </RequireValidator>
        }
      />
      <Route
        path="/validator/documents/:documentId"
        element={
          <RequireValidator>
            <ValidatorDocumentPage />
          </RequireValidator>
        }
      />
      <Route
        path="/sign-in"
        element={
          <RequireSignedOut>
            <SignInPage />
          </RequireSignedOut>
        }
      />
      <Route
        path="/create-account"
        element={
          <RequireSignedOut>
            <CreateAccountPage />
          </RequireSignedOut>
        }
      />
      <Route
        path="/account-created"
        element={
          <RequireSignedIn>
            <AccountCreatedPage />
          </RequireSignedIn>
        }
      />
      <Route
        path="/documents"
        element={
          <RequireSignedIn>
            <DocumentsPage />
          </RequireSignedIn>
        }
      />
      <Route
        path="/studyroom"
        element={
          <RequireSignedIn>
            <StudyRoomPage />
          </RequireSignedIn>
        }
      />
      <Route
        path="/studyroom/:documentId"
        element={
          <RequireSignedIn>
            <LessonPage />
          </RequireSignedIn>
        }
      />
      <Route
        path="/studyroom/:documentId/flashcards"
        element={
          <RequireSignedIn>
            <FlashcardsPage />
          </RequireSignedIn>
        }
      />
      <Route
        path="/studyroom/:documentId/quiz"
        element={
          <RequireSignedIn>
            <QuizPage />
          </RequireSignedIn>
        }
      />
      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  );

  return isValidatorRoute ? (
    <ValidatorLayout>{routes}</ValidatorLayout>
  ) : (
    <Layout>{routes}</Layout>
  );
}

export default App;
