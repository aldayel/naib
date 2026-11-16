// The page: owns all state (current run, live trace, gate report) and lays out the three
// panes. Every action follows the same path: POST -> listen to live events -> reload the run.
import { useEffect, useRef, useState } from "react";

import { answerQuestion, decideSection, getConfig, getRun, signIn, signOut, startRun, storedCode, subscribe } from "./api";
import { AccessScreen } from "./components/AccessScreen";
import { AnswerPane } from "./components/AnswerPane";
import { InputPane } from "./components/InputPane";
import { SourceModal } from "./components/SourceModal";
import { TracePane } from "./components/TracePane";
import { label, ROLES } from "./labels";
import { describeError, type UiError } from "./run";
import type { Config, Decision, GateReport, Mode, OpenCitation, Role, RunEvent, RunView, ToolCall, UseCase } from "./types";

export function App() {
  const [config, setConfig] = useState<Config | null>(null);
  const [role, setRole] = useState<Role | null>(null); // null until the backend has told us
  const [useCase, setUseCase] = useState<UseCase>("UC-1");
  const [mode, setMode] = useState<Mode>("agent");
  const [run, setRun] = useState<RunView | null>(null); // last full view of the current run
  const [trace, setTrace] = useState<ToolCall[]>([]); // tool calls, appended live
  const [gate, setGate] = useState<GateReport | null>(null);
  const [busy, setBusy] = useState(false); // true while the backend is working
  const [error, setError] = useState<UiError | null>(null);
  const [brief, setBrief] = useState<RunView | null>(null); // last completed UC-2 run
  const [openCitation, setOpenCitation] = useState<OpenCitation | null>(null);
  const [focusInput, setFocusInput] = useState(0); // bumped to move focus to the textarea
  const stopListening = useRef<() => void>(() => {});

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
    return () => stopListening.current();
  }, []);

  /** Forget the access code and start from a clean page (the access screen). */
  function logout() {
    signOut();
    window.location.reload();
  }

  /** Live events only feed the trace pane; the answer comes from the reload at the end. */
  function onEvent(event: RunEvent) {
    if (event.type === "tool_call" && event.seq !== undefined && event.tool !== undefined) {
      const call: ToolCall = {
        seq: event.seq,
        tool: event.tool,
        args: event.args ?? {},
        result_count: event.result_count ?? null,
        error: event.error ?? null,
        latency_ms: event.latency_ms ?? null,
      };
      setTrace((calls) => (calls.some((old) => old.seq === call.seq) ? calls : [...calls, call]));
    }
    if (event.type === "gate" && event.report) setGate(event.report);
  }

  /** The stream ended: load the stored run, which is the authoritative record. */
  async function reload(runId: string) {
    try {
      const view = await getRun(runId);
      setRun(view);
      setTrace(view.trace);
      setGate(view.gate_report?.final ?? null);
      if (view.use_case === "UC-2" && view.status === "completed") setBrief(view);
      if (view.status === "running") {
        setError({ message: "انقطع البث المباشر قبل انتهاء المهمة. أعد المحاولة.", detail: "" });
      }
    } catch (reason) {
      setError(describeError(reason));
    } finally {
      setBusy(false);
    }
  }

  /** Send one request (start, answer or decision), then follow the run it belongs to. */
  async function follow(send: () => Promise<{ id: string }>) {
    setBusy(true);
    setError(null);
    setGate(null);
    try {
      const { id } = await send();
      stopListening.current = subscribe(id, onEvent, () => void reload(id));
    } catch (reason) {
      setError(describeError(reason));
      setBusy(false);
    }
  }

  function start(text: string) {
    setRun(null);
    setTrace([]);
    if (useCase === "UC-1") void follow(() => startRun("UC-1", { question: text }, mode));
    if (useCase === "UC-2") void follow(() => startRun("UC-2", { facts: text }, mode));
    if (useCase === "UC-3" && brief) {
      // The fixed workflow (baseline) has no memo, so a memo always runs as the agent.
      void follow(() => startRun("UC-3", { brief_run_id: brief.id, position: text }, "agent"));
    }
  }

  function answer(text: string) {
    if (run) void follow(() => answerQuestion(run.id, text));
  }

  function decide(sectionKey: string, decision: Decision, text: string) {
    if (run) void follow(() => decideSection(run.id, sectionKey, decision, text));
  }

  function draftMemo() {
    setUseCase("UC-3");
    setFocusInput((count) => count + 1);
  }

  return (
    <>
      <header className="top">
        <h1>نائب</h1>
        <p>مساعد بحث في القانون التجاري السعودي — كل ادعاء موثَّق باقتباس تم التحقق منه</p>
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
        <main className="panes">
          <InputPane
            config={config}
            role={role}
            useCase={useCase}
            onUseCase={setUseCase}
            mode={mode}
            onMode={setMode}
            busy={busy}
            brief={brief}
            focusInput={focusInput}
            onStart={start}
          />
          <TracePane trace={trace} gate={gate} run={run} busy={busy} budget={config?.tool_call_budget ?? null} />
          <AnswerPane
            run={run}
            role={role}
            busy={busy}
            onOpenCitation={setOpenCitation}
            onAnswer={answer}
            onDecide={decide}
            onDraftMemo={draftMemo}
          />
        </main>
      )}
      {openCitation && <SourceModal open={openCitation} onClose={() => setOpenCitation(null)} />}
    </>
  );
}
