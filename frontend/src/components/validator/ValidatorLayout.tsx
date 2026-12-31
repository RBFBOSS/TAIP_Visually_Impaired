import { useEffect, useState, type ReactNode } from "react";
import { Link, useNavigate } from "react-router";
import { useAuth } from "../../auth/useAuth";
import "../../pages/validator/validator.css";

type ThemeChoice = "light" | "dark" | "system";

const THEME_KEY = "evis-theme";
const THEME_OPTIONS: { value: ThemeChoice; label: string }[] = [
  { value: "light", label: "Light" },
  { value: "dark", label: "Dark" },
  { value: "system", label: "System" },
];

function readTheme(): ThemeChoice {
  try {
    const stored = window.localStorage.getItem(THEME_KEY);
    if (stored === "light" || stored === "dark" || stored === "system") {
      return stored;
    }
  } catch {
    /* Storage blocked: fall back to system. */
  }
  return "system";
}

function applyTheme(theme: ThemeChoice) {
  if (theme === "light" || theme === "dark") {
    document.documentElement.setAttribute("data-theme", theme);
  } else {
    document.documentElement.removeAttribute("data-theme");
  }
}

export default function ValidatorLayout({ children }: { children: ReactNode }) {
  const { session, signOut, busy } = useAuth();
  const navigate = useNavigate();
  const [theme, setTheme] = useState<ThemeChoice>(() => readTheme());

  useEffect(() => {
    applyTheme(theme);
  }, [theme]);

  useEffect(() => {
    function onSetTheme(event: Event) {
      const value = (event as CustomEvent<ThemeChoice>).detail;
      if (value === "light" || value === "dark" || value === "system") {
        setTheme(value);
        try {
          window.localStorage.setItem(THEME_KEY, value);
        } catch {
          /* Ignore storage errors. */
        }
      }
    }
    window.addEventListener("evis:set-theme", onSetTheme);
    return () => window.removeEventListener("evis:set-theme", onSetTheme);
  }, []);

  function handleThemeChange(next: ThemeChoice) {
    setTheme(next);
    try {
      window.localStorage.setItem(THEME_KEY, next);
    } catch {
      /* Ignore storage errors. */
    }
  }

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
            <div
              className="v-theme-switch"
              role="group"
              aria-label="Color theme"
            >
              {THEME_OPTIONS.map((option) => (
                <button
                  key={option.value}
                  type="button"
                  className={`v-theme-switch__btn${theme === option.value ? " is-active" : ""}`}
                  aria-pressed={theme === option.value}
                  onClick={() => handleThemeChange(option.value)}
                >
                  {option.label}
                </button>
              ))}
            </div>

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
