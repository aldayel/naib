// Shown instead of the three panes when the backend needs an access code and the user
// has not given a valid one yet. The backend, not this screen, enforces access.
import { useState, type FormEvent } from "react";

import { ApiError, signIn } from "../api";
import type { Role } from "../types";

interface Props {
  onSignedIn: (role: Role) => void;
}

export function AccessScreen({ onSignedIn }: Props) {
  const [code, setCode] = useState("");
  const [checking, setChecking] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent) {
    event.preventDefault();
    setChecking(true);
    setError("");
    try {
      onSignedIn(await signIn(code.trim()));
    } catch (reason) {
      const wrongCode = reason instanceof ApiError && reason.status === 401;
      setError(wrongCode ? "رمز الدخول غير صحيح." : "تعذّر الاتصال بالخادم.");
      setChecking(false);
    }
  }

  return (
    <main className="access">
      <section className="pane" aria-labelledby="access-title">
        <h2 id="access-title">الدخول</h2>
        <form onSubmit={submit}>
          <label htmlFor="access-code">رمز الدخول</label>
          <input
            id="access-code"
            type="password"
            autoComplete="current-password"
            autoFocus
            value={code}
            onChange={(event) => setCode(event.target.value)}
          />
          <button type="submit" className="primary" disabled={checking || !code.trim()}>
            {checking ? "جارٍ التحقق…" : "دخول"}
          </button>
        </form>
        {error && (
          <p className="banner warn" role="alert">
            {error}
          </p>
        )}
        <p className="hint">الرمز يحدد الصلاحية: محامٍ (كل المهام) أو طالب (السؤال البحثي وملخص القضية فقط).</p>
      </section>
    </main>
  );
}
