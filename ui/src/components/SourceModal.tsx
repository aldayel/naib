// The source viewer: a modal with the full text of a cited source, the quoted span
// highlighted and scrolled into view. It uses the native <dialog> element, which already
// traps keyboard focus, closes on Escape and returns focus to the chip that opened it.
import { useEffect, useRef, useState, type MouseEvent } from "react";

import { getSource } from "../api";
import { describeError, splitAtQuote } from "../run";
import type { OpenCitation } from "../types";
import { SourceTitle } from "./CitationChip";

interface Props {
  open: OpenCitation;
  onClose: () => void;
}

export function SourceModal({ open, onClose }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const mark = useRef<HTMLElement>(null);
  const [text, setText] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { citation, runId } = open;

  useEffect(() => {
    // Open as a modal once. (React's development mode runs effects twice, hence the check.)
    if (dialog.current && !dialog.current.open) dialog.current.showModal();
  }, []);

  useEffect(() => {
    getSource(runId, citation.source.source_id)
      .then((source) => setText(source.text))
      .catch((reason: unknown) => setError(describeError(reason).message));
  }, [runId, citation]);

  useEffect(() => {
    mark.current?.scrollIntoView({ block: "center" });
  }, [text]);

  /** A click on the dark backdrop lands on the <dialog> itself, not on its content. */
  function closeOnBackdrop(event: MouseEvent<HTMLDialogElement>) {
    if (event.target === dialog.current) dialog.current?.close();
  }

  const [before, quoted, after] = text === null ? ["", "", ""] : splitAtQuote(text, citation);

  return (
    <dialog ref={dialog} className="source" aria-labelledby="source-title" onClose={onClose} onClick={closeOnBackdrop}>
      <header>
        <h2 id="source-title">
          <SourceTitle source={citation.source} />
        </h2>
        <button type="button" autoFocus onClick={() => dialog.current?.close()}>
          إغلاق
        </button>
      </header>
      <p className="hint">
        معرّف المصدر: <bdi className="code">{citation.source.source_id}</bdi> — النص المظلَّل هو الاقتباس الذي تحققت منه
        البوابة.
      </p>
      {error && <p role="alert">{error}</p>}
      {text === null && !error && <p role="status">جارٍ تحميل نص المصدر…</p>}
      {text !== null && (
        <div className="source-text" tabIndex={0} aria-label="نص المصدر">
          {before}
          {quoted && (
            <mark ref={mark} data-testid="source-highlight">
              {quoted}
            </mark>
          )}
          {after}
          {!quoted && <p className="note">تعذّر تحديد موضع الاقتباس في النص: «{citation.quote}»</p>}
        </div>
      )}
    </dialog>
  );
}
