import { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { RunResult, TutorMessage, TutorMode, tutorApi } from "../api";

const INTERVIEW_SECONDS = 45 * 60;

const MODE_INFO: Record<TutorMode, { title: string; blurb: string; start: string; placeholder: string }> = {
  coach: {
    title: "Coach",
    blurb:
      "Qwen walks you through the same 10-step framework on every problem, one step at a time. You do the thinking; it asks the questions, gives hints when you're stuck, and checks your code.",
    start: "Start coaching",
    placeholder: "Explain your thinking... (Enter to send, Shift+Enter for a new line)",
  },
  interview: {
    title: "Mock interview",
    blurb:
      "A 45-minute staff-level coding interview. Clarify, explain your approach, get buy-in, code, test, and analyze. Think out loud: type what you'd say. End it any time for a scored debrief.",
    start: "Start interview",
    placeholder: "Say it out loud, here... (Enter to send, Shift+Enter for a new line)",
  },
};

interface Saved {
  messages: TutorMessage[];
  startedAt: number | null;
  ended: boolean;
}

const EMPTY: Saved = { messages: [], startedAt: null, ended: false };

function load(key: string): Saved {
  try {
    const raw = localStorage.getItem(key);
    if (!raw) return EMPTY;
    const saved: Saved = { ...EMPTY, ...JSON.parse(raw) };
    // A reload mid-reply leaves an empty assistant bubble behind; drop it.
    return { ...saved, messages: saved.messages.filter((m) => m.content) };
  } catch {
    return EMPTY;
  }
}

function formatClock(seconds: number): string {
  const s = Math.max(0, seconds);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

interface Props {
  problemSlug: string;
  mode: TutorMode;
  code: string;
  lastRun: RunResult | null;
  visible: boolean;
}

export default function TutorPanel({ problemSlug, mode, code, lastRun, visible }: Props) {
  const storageKey = `tutor:${problemSlug}:${mode}`;
  const [state, setState] = useState<Saved>(() => load(storageKey));
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [now, setNow] = useState(Date.now());
  const abortRef = useRef<AbortController | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const info = MODE_INFO[mode];

  // The parent remounts this component per problem (key={slug}), so storageKey never changes
  // under a mounted panel and the saved state can't be written to the wrong problem.
  useEffect(() => {
    localStorage.setItem(storageKey, JSON.stringify(state));
  }, [storageKey, state]);

  useEffect(() => {
    if (visible) bottomRef.current?.scrollIntoView({ block: "end" });
  }, [state.messages, visible]);

  useEffect(() => {
    if (mode !== "interview" || !state.startedAt || state.ended) return;
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, [mode, state.startedAt, state.ended]);

  useEffect(() => () => abortRef.current?.abort(), []);

  const send = async (history: TutorMessage[], action?: "start" | "debrief") => {
    const controller = new AbortController();
    abortRef.current = controller;
    setStreaming(true);
    setError(null);
    setState((s) => ({ ...s, messages: [...history, { role: "assistant", content: "" }] }));
    try {
      await tutorApi.chat(
        problemSlug,
        { mode, messages: history, code, last_run: lastRun, action },
        (chunk) =>
          setState((s) => {
            const msgs = s.messages.slice();
            const last = msgs[msgs.length - 1];
            if (!last || last.role !== "assistant") return s; // reset while streaming
            msgs[msgs.length - 1] = { ...last, content: last.content + chunk };
            return { ...s, messages: msgs };
          }),
        controller.signal
      );
    } catch (e) {
      if ((e as Error).name !== "AbortError") {
        setError("Couldn't reach the tutor. Is the backend running?");
        setState((s) => ({ ...s, messages: history }));
      }
    }
    setStreaming(false);
  };

  const start = () => {
    setState({ messages: [], startedAt: Date.now(), ended: false });
    setNow(Date.now());
    send([], "start");
  };

  const submit = () => {
    const text = input.trim();
    if (!text || streaming) return;
    setInput("");
    send([...state.messages, { role: "user", content: text }]);
  };

  const endInterview = () => {
    setState((s) => ({ ...s, ended: true }));
    send(state.messages, "debrief");
  };

  const reset = () => {
    abortRef.current?.abort();
    setState(EMPTY);
    setError(null);
  };

  const remaining = state.startedAt
    ? INTERVIEW_SECONDS - Math.floor((now - state.startedAt) / 1000)
    : INTERVIEW_SECONDS;
  const started = state.messages.length > 0;

  return (
    <div className="tutor-panel" style={{ display: visible ? "flex" : "none" }}>
      <div className="tutor-toolbar">
        <span className="tutor-title">{info.title}</span>
        {mode === "interview" && started && (
          <span className={`tutor-clock ${remaining <= 0 ? "over" : remaining < 300 ? "low" : ""}`}>
            {state.ended ? "Interview ended" : remaining > 0 ? formatClock(remaining) : `+${formatClock(-remaining)} over`}
          </span>
        )}
        <span className="tutor-spacer" />
        {mode === "interview" && started && !state.ended && (
          <button className="hint-toggle" onClick={endInterview} disabled={streaming}>
            End & get debrief
          </button>
        )}
        {started && (
          <button className="reset-btn" onClick={reset}>
            {mode === "interview" ? "New interview" : "Restart"}
          </button>
        )}
      </div>

      {!started ? (
        <div className="tutor-intro">
          <p>{info.blurb}</p>
          <p className="tutor-note">
            The tutor sees your editor and your latest test run every time you send a message.
          </p>
          {error && <div className="tutor-error">{error}</div>}
          <button className="submit-btn tutor-start" onClick={start} disabled={streaming}>
            {info.start}
          </button>
        </div>
      ) : (
        <div className="tutor-messages">
          {state.messages.map((m, i) => (
            <div key={i} className={`tutor-msg ${m.role}`}>
              <div className="tutor-who">
                {m.role === "user" ? "You" : mode === "interview" ? "Interviewer" : "Coach"}
              </div>
              {m.content ? (
                <ReactMarkdown remarkPlugins={[remarkGfm]}>{m.content}</ReactMarkdown>
              ) : (
                <span className="tutor-typing">thinking...</span>
              )}
            </div>
          ))}
          {error && <div className="tutor-error">{error}</div>}
          <div ref={bottomRef} />
        </div>
      )}

      {started && !state.ended && (
        <div className="tutor-input">
          <textarea
            value={input}
            placeholder={info.placeholder}
            rows={3}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                submit();
              }
            }}
          />
          <button className="submit-btn" onClick={submit} disabled={streaming || !input.trim()}>
            {streaming ? "..." : "Send"}
          </button>
        </div>
      )}
    </div>
  );
}
