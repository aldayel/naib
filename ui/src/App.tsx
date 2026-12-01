// The application shell: loads /config, asks for an access code when the backend wants one,
// draws the header and navigation, and shows the page named in the URL (router.ts).
import { useEffect, useState } from "react";

import { getConfig, signIn, signOut, storedCode } from "./api";
import { AccessScreen } from "./components/AccessScreen";
import { label, ROLES } from "./labels";
import { AboutPage } from "./pages/AboutPage";
import { AuditPage } from "./pages/AuditPage";
import { DashboardPage } from "./pages/DashboardPage";
import { EvalPage } from "./pages/EvalPage";
import { HistoryPage } from "./pages/HistoryPage";
import { HomePage } from "./pages/HomePage";
import { JudgmentsPage } from "./pages/JudgmentsPage";
import { LibraryPage } from "./pages/LibraryPage";
import { WorkspacePage } from "./pages/WorkspacePage";
import { go, href, PAGES, useRoute } from "./router";
import { describeError, type UiError } from "./run";
import type { Config, Preset, Role } from "./types";

export function App() {
  const route = useRoute();
  const [config, setConfig] = useState<Config | null>(null);
  const [role, setRole] = useState<Role | null>(null); // null until the backend has told us
  const [error, setError] = useState<UiError | null>(null);
  const [preset, setPreset] = useState<Preset | null>(null);

  useEffect(() => {
    getConfig()
      .then((loaded) => {
        setConfig(loaded);
        if (!loaded.auth_required) {
          setRole("lawyer"); // open backend: no code needed
        } else if (storedCode()) {
          // A code saved earlier in this tab is checked again; a wrong one leads to the access screen.
          signIn(storedCode()).then(setRole, () => undefined);
        }
      })
      .catch((reason: unknown) => setError(describeError(reason)));
  }, []);

  /** Forget the access code and start from a clean page (the access screen). */
  function logout() {
    signOut();
    window.location.reload();
  }

  /** An example from the home page: put it in the workspace and go there. */
  function tryExample(example: Preset) {
    setPreset({ ...example });
    go("workspace");
  }

  return (
    <>
      <header className="top">
        <a className="brand" href={href("home")}>
          <span className="brand-mark" aria-hidden="true">
            ن
          </span>
          <span>
            <strong>نائب</strong>
            <small>مساعد البحث في القانون التجاري السعودي</small>
          </span>
        </a>
        <nav aria-label="الصفحات">
          {PAGES.map((item) => (
            <a key={item.page} href={href(item.page)} aria-current={route.page === item.page ? "page" : undefined}>
              {item.label}
            </a>
          ))}
        </nav>
        {config?.auth_required && role && (
          <div className="session">
            <span data-testid="role">{label(ROLES, role)}</span>
            <button type="button" onClick={logout}>
              خروج
            </button>
          </div>
        )}
      </header>
      {error && (
        <p className="error" role="alert">
          {error.message} {error.detail && <bdi className="detail">{error.detail}</bdi>}
        </p>
      )}
      {config?.auth_required && !role && <AccessScreen onSignedIn={setRole} />}
      {role && (
        <>
          {route.page === "home" && <HomePage config={config} onTry={tryExample} />}
          <WorkspacePage
            config={config}
            role={role}
            hidden={route.page !== "workspace"}
            runId={route.page === "workspace" ? route.params.get("run") : null}
            preset={preset}
          />
          {route.page === "history" && <HistoryPage />}
          {route.page === "library" && <LibraryPage />}
          {route.page === "judgments" && <JudgmentsPage />}
          {route.page === "dashboard" && <DashboardPage />}
          {route.page === "eval" && <EvalPage />}
          {route.page === "about" && <AboutPage />}
          {route.page === "audit" && <AuditPage />}
        </>
      )}
      <footer className="foot">
        <p>
          نائب — مشروع مقرر SWE 485، جامعة الملك سعود. مُعدّ بمساعدة الذكاء الاصطناعي — يتطلب مراجعة المحامي.
        </p>
      </footer>
    </>
  );
}
