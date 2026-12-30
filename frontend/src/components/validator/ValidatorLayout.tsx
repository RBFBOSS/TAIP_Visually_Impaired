import type { ReactNode } from "react";
import { Link, useNavigate } from "react-router";
import { useAuth } from "../../auth/useAuth";
import "../../pages/validator/validator.css";

export default function ValidatorLayout({ children }: { children: ReactNode }) {
  const { session, signOut, busy } = useAuth();
  const navigate = useNavigate();

  async function handleSignOut() {
    try {
      await signOut();
    } finally {
      navigate("/sign-in?signed-out=1");
    }
  }

  return (
    <div className="validator-app">
      <header className="validator-topbar">
        <div className="validator-topbar__inner">
          <Link to="/validator" className="validator-brand">
            <span className="validator-brand__logo" aria-hidden="true">
              E
            </span>
            <span className="validator-brand__title">EVIS Validator</span>
            <span className="validator-brand__tag">Review Portal</span>
          </Link>

          <div className="validator-topbar__user">
            {session && (
              <div className="validator-user-meta">
                <strong>{session.fullName}</strong>
                <span>{session.email}</span>
              </div>
            )}
            <button
              type="button"
              className="v-btn v-btn--sm"
              disabled={busy}
              onClick={handleSignOut}
            >
              Sign out
            </button>
          </div>
        </div>
      </header>
      <main className="validator-main">{children}</main>
    </div>
  );
}
