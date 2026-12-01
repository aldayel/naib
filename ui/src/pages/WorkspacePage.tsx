// The workspace: owns the state of the current run (live trace, gate report, answer) and lays
// out the three panes. Every action follows the same path: POST -> listen to live events ->
// reload the run. It stays mounted while the user visits other pages, so a run in progress
// keeps streaming. A run id in the URL (#/workspace?run=<id>) reopens a stored run.
import { useEffect, useRef, useState } from "react";

import { answerQuestion, decideSection, getRun, startRun, subscribe } from "../api";
import { AnswerPane } from "../components/AnswerPane";
import { InputPane } from "../components/InputPane";
import { SourceModal } from "../components/SourceModal";
import { TracePane } from "../components/TracePane";
import { href } from "../router";
import { describeError, type UiError } from "../run";
import type {
  Config,
  Decision,
  GateReport,
  Mode,
  OpenCitation,
  Preset,
  Role,
  RunEvent,
  RunView,
  ToolCall,
  UseCase,
} from "../types";

interface Props {
  config: Config | null;
  role: Role;
  hidden: boolean;
  runId: string | null; // a stored run to show, from the URL
  preset: Preset | null; // an example chosen on the home page
}

export function WorkspacePage({ config, role, hidden, runId, preset }: Props) {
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

  useEffect(() => () => stopListening.current(), []);

  useEffect(() => {
    if (!preset) return;
    setUseCase(preset.useCase);
    setFocusInput((count) => count + 1);
  }, [preset]);

  useEffect(() => {
    if (runId && runId !== run?.id) {
      stopListening.current();
      setBusy(true);
      setError(null);
      void reload(runId);
    }
    // Only a new id in the URL should trigger this, not every change of the current run.
  }, [runId]);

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

  /** Load the stored run, which is the authoritative record. A run still working is followed. */
  async function reload(id: string) {
    try {
      const view = await getRun(id);
      setRun(view);
      setTrace(view.trace);
      setGate(view.gate_report?.final ?? null);
      if (view.use_case !== "UC-3") setUseCase(view.use_case);
      if (view.use_case === "UC-2" && view.status === "completed") setBrief(view);
      if (view.status === "running") {
        stopListening.current = subscribe(id, onEvent, () => void reload(id));
        return; // still busy: the stream's end calls reload again
      }
    } catch (reason) {
      setError(describeError(reason));
    }
    setBusy(false);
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
    <div className="page workspace" hidden={hidden}>
      <div className="page-head">
        <div>
          <h2 className="page-title">مساحة العمل</h2>
          <p className="page-lead">
            اختر نوع المهمة واكتب سؤالك أو وقائع النزاع. يظهر كل استدعاء أداة في السجل لحظة حدوثه، ولا تظهر في
            الإجابة إلا الادعاءات التي اجتازت بوابة التحقق من الاستشهادات.
          </p>
        </div>
        {run && (
          <div className="run-actions">
            <p className="run-id">
              المهمة <bdi>{run.id.slice(0, 8)}</bdi>
            </p>
            {!busy && (
              <a className="button small" href={href("audit", { run: run.id })}>
                سجل التدقيق
              </a>
            )}
          </div>
        )}
      </div>
      {error && (
        <p className="error" role="alert">
          {error.message} {error.detail && <bdi className="detail">{error.detail}</bdi>}
        </p>
      )}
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
          preset={preset}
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
      {openCitation && <SourceModal open={openCitation} onClose={() => setOpenCitation(null)} />}
    </div>
  );
}
