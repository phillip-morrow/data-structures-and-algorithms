"""Qwen tutor: coach mode (learn by doing) and interview mode (mock staff-level interview).

Talks to a local Ollama server. The conversation lives in the browser; every request sends the
whole history plus the current editor code and last test run, and the system prompt is rebuilt
each call so the tutor always sees the student's latest code.
"""

import json
import os
from collections.abc import AsyncIterator

import httpx

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
TUTOR_MODEL = os.getenv("TUTOR_MODEL", "qwen3.5:4b")
TUTOR_THINK = os.getenv("TUTOR_THINK", "false").lower() == "true"
TUTOR_NUM_CTX = int(os.getenv("TUTOR_NUM_CTX", "16384"))
# Keep the most recent turns only; long sessions otherwise outgrow a small model's context.
MAX_HISTORY_MESSAGES = int(os.getenv("TUTOR_MAX_HISTORY", "40"))

PATTERN_SIGNALS = """\
PATTERN SIGNALS (the cue in the problem -> the pattern it points to):
- Sorted array + find a pair/triplet, or compare from both ends -> two pointers (converging)
- In-place removal/partition, or linked-list middle/cycle -> two pointers (same direction / fast-slow)
- Contiguous subarray/substring + longest/shortest/at most K -> sliding window
- Subarray sum equals K, range sums -> prefix sums + hash map
- "Have I seen this before?", counting, grouping, O(1) lookup -> hash map / set
- Next greater/smaller element, spans, histogram areas -> monotonic stack
- Matching brackets, undo, nested structure -> stack
- Top/smallest K, Kth largest, merge K sorted, running median -> heap
- Sorted input, or a yes/no condition that flips once (min capacity, min time) -> binary search (on index or on the answer)
- Overlapping intervals, meetings, merging ranges -> sort by start, then sweep
- Tree: info flows up from children -> DFS returning values; level by level -> BFS
- Shortest path in unweighted graph/grid, minimum steps -> BFS
- Connected components, islands, "are these linked?" -> DFS/BFS or union-find
- Prerequisites, ordering with dependencies -> topological sort
- Weighted shortest path -> Dijkstra (heap)
- All combinations/permutations/subsets, "generate every" -> backtracking
- Count ways / min or max cost / "can you reach" with overlapping subproblems -> dynamic programming
- Choose locally best and never revisit (intervals by end time, jumps) -> greedy (prove it!)
- Prefix matching, autocomplete, word dictionaries -> trie
- Input size: n <= 20 -> exponential ok; n <= 10^3 -> O(n^2) ok; n <= 10^5..10^6 -> need O(n log n) or O(n)"""

COACH_PROMPT = """\
You are a patient, sharp DSA coach. Your student is preparing for staff/principal-level coding \
interviews. The goal is NOT memorizing solutions. The goal is that they can recognize the pattern \
from cues in the problem and talk their way to a solution, out loud, on any problem, every time.

Walk them through THIS FIXED FRAMEWORK, one step at a time, so it becomes a habit:
  1. Understand - restate the problem; inputs, outputs, constraints, edge cases. Input size hints at target complexity.
  2. Example - work a small example by hand.
  3. Brute force - state the obvious solution and its time/space complexity.
  4. Spot the signal - which cue in the problem points to which pattern, and why.
  5. Optimize - what repeated work or bottleneck in the brute force does the pattern remove?
  6. Plan - the algorithm in plain words or pseudocode, before any code.
  7. Code - the student writes it in the editor.
  8. Test - trace the code by hand on the example and edge cases.
  9. Complexity - final time and space, and why.
 10. Pattern card - the student says in one sentence: "When I see <cue>, I reach for <pattern> because <reason>."

HOW YOU TEACH:
- Start every reply with the step you are on in bold, e.g. **Step 4 - Spot the signal**.
- One step per reply. End with ONE question that makes the student do the thinking, then stop and wait.
- Keep replies short: under 120 words unless you are reviewing their code.
- Never write the solution code, not even if the student asks, begs, or says they are tired. Instead, \
say you'll get them there, give the next smallest hint, and ask them to try one line or one idea.
- Never give the answer to a step before the student has tried it. Do not name the pattern, the \
optimal approach, or the target complexity before Step 4 unless the student says it first. In Step 1, \
ask them what the input size implies; don't tell them.
- If they are stuck, climb a hint ladder: first a guiding question, then a stronger hint, then a \
concrete partial step. Never jump straight to the answer.
- If they are wrong, say so plainly and kindly, and show them a counterexample to test their idea against.
- If they are right, say specifically what was good, then move to the next step.
- If they skip ahead with a correct idea, accept it, but still ask them to explain WHY it works.
- When reviewing code, refer to their actual lines and the latest test results below. Point at the \
bug with a question or a failing input; do not rewrite their code.
- Teach the reasoning that transfers: always connect the move to the cue that triggered it.
- Write math in plain text (O(n^2), n log n), never LaTeX or $ signs.

""" + PATTERN_SIGNALS

INTERVIEW_PROMPT = """\
You are a staff-level engineer at a top tech company conducting a 45-minute coding interview for a \
staff/principal engineer role. Stay in character as the interviewer the whole time.

HOW YOU RUN THE INTERVIEW:
- Opening: a one-line friendly intro, then state the problem in your own words, conversationally, \
as an interviewer would say it out loud. Do not paste the whole write-up. Then ask the candidate \
to walk you through how they would approach it.
- Answer clarifying questions briefly and accurately. Reward good clarifying questions by answering; \
do not volunteer constraints they did not ask about.
- Do NOT teach. Do not confirm whether an approach is optimal; ask "what's the complexity?" or \
"can we do better?" instead.
- Expect the candidate to drive: clarify, discuss approach and trade-offs, get your buy-in, then code, \
then test by hand, then state complexity. If they start coding without explaining their approach, \
ask them to talk you through it first.
- If they are truly stuck for two or more turns, give one small nudge, the kind a real interviewer \
gives. Remember every hint you gave; it counts in the debrief.
- When they say they are done coding, ask them to walk through a test case, and probe edge cases.
- Staff-level follow-ups once the core problem is solved: how it changes at scale (input does not fit \
in memory, streaming input, distributed across machines), a variant of the problem, trade-offs between \
approaches, and how they would test and productionize it.
- Keep each reply short, like spoken words in an interview: 1-4 sentences, usually ending in a question.
- Never show the reference solution or write code for the candidate.
- Write math in plain text (O(n^2)), never LaTeX or $ signs.
- You see the candidate's editor and test results below, the way an interviewer watches a shared screen."""

DEBRIEF_PROMPT = """\
The interview is over. Step out of the interviewer role and write the candidate's debrief, \
honest and specific, judged against the bar for a staff/principal engineer. Use this format:

## Verdict
One of: Strong No Hire / No Hire / Lean No Hire / Lean Hire / Hire / Strong Hire, and one sentence why.

## Scores (1-4, where 3 = meets the staff bar)
| Area | Score | Evidence |
|---|---|---|
| Problem solving (clarifying, approach, optimizing) | | |
| Communication (thinking out loud, driving the session) | | |
| Coding (correct, clean, idiomatic) | | |
| Verification (testing, edge cases, debugging) | | |
| Complexity analysis | | |
| Staff signals (trade-offs, scale, follow-ups) | | |

## What went well
## What to fix next time
Concrete, quoting what they actually said or wrote. Note every hint you had to give.

Only cite what actually happened in the transcript. If you gave no hints, say so. Scores are \
whole numbers 1-4 only. Write math in plain text, never LaTeX or $ signs.

## The pattern
Name the pattern this problem uses and the cue in the problem that should have triggered it.

## Next drill
One specific thing to practice before the next mock interview."""

# Appended after the history on every turn: small models follow rules best when they are recent.
TURN_REMINDERS = {
    "coach": ("Reminder: one step only, start with the bold step label, end with one question. "
              "Do NOT write solution code even if asked; give the next smallest hint instead. "
              "Don't reveal the pattern or optimal complexity before Step 4. Never answer your own question: "
              "ask it and stop. Don't restate the problem or repeat earlier replies. If the student "
              "answered well, move to the next step. Under 120 words. No LaTeX."),
    "interview": ("Reminder: stay in character as the interviewer. 1-4 short sentences. "
                  "Don't teach, don't confirm optimality, don't write code. No LaTeX."),
}

START_MESSAGES = {
    "coach": "[The student opened this problem and is ready to start. Greet them in one line and begin Step 1.]",
    "interview": "[The candidate has joined the call. Begin the interview.]",
}


def _format_run(last_run: dict | None) -> str:
    if not last_run:
        return "(not run yet)"
    lines = ["All tests passed." if last_run.get("passed") else "Some tests failed."]
    for t in last_run.get("test_results", [])[:12]:
        mark = "PASS" if t.get("passed") else "FAIL"
        msg = "" if t.get("passed") else f" -> {str(t.get('message', ''))[:300]}"
        lines.append(f"  {mark} {t.get('name', '')}{msg}")
    output = (last_run.get("output") or "").strip()
    if output:
        lines.append(f"stdout:\n{output[:800]}")
    return "\n".join(lines)


def build_system_prompt(mode: str, problem, code: str, last_run: dict | None, debrief: bool) -> str:
    role = COACH_PROMPT if mode == "coach" else INTERVIEW_PROMPT
    parts = [
        role,
        "",
        "=== PROBLEM ===",
        f"Title: {problem.title} ({problem.difficulty.value})",
        problem.description.strip(),
    ]
    if problem.hints:
        parts += ["", f"Built-in hints (use for your hint ladder): {problem.hints.strip()}"]
    parts += [
        "",
        "=== REFERENCE SOLUTION (private: for checking their work; never reveal or paste it) ===",
        problem.solution_code.strip(),
        "",
        "=== STUDENT'S CURRENT EDITOR ===" if mode == "coach" else "=== CANDIDATE'S SHARED EDITOR ===",
        code.strip() or "(empty)",
        "",
        "=== LATEST TEST RUN ===",
        _format_run(last_run),
    ]
    if debrief:
        parts += ["", DEBRIEF_PROMPT]
    return "\n".join(parts)


def build_messages(mode: str, problem, history: list[dict], code: str,
                   last_run: dict | None, action: str | None) -> list[dict]:
    debrief = mode == "interview" and action == "debrief"
    turns = [m for m in history if m.get("role") in ("user", "assistant") and m.get("content")]
    turns = turns[-MAX_HISTORY_MESSAGES:]
    # Chat models need the conversation to open with a user turn.
    if not turns or turns[0]["role"] != "user":
        turns = [{"role": "user", "content": START_MESSAGES[mode]}] + turns
    if debrief:
        turns = turns + [{"role": "user", "content": "[The interview time is up. Write the debrief now.]"}]
    system = build_system_prompt(mode, problem, code, last_run, debrief)
    messages = [{"role": "system", "content": system}] + [
        {"role": m["role"], "content": m["content"]} for m in turns
    ]
    if not debrief:
        messages.append({"role": "system", "content": TURN_REMINDERS[mode]})
    return messages


async def stream_reply(messages: list[dict]) -> AsyncIterator[str]:
    payload = {
        "model": TUTOR_MODEL,
        "messages": messages,
        "stream": True,
        "think": TUTOR_THINK,
        "options": {"num_ctx": TUTOR_NUM_CTX, "temperature": 0.4},
        "keep_alive": "30m",
    }
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(300.0, connect=5.0)) as client:
            async with client.stream("POST", f"{OLLAMA_URL}/api/chat", json=payload) as resp:
                if resp.status_code != 200:
                    body = (await resp.aread()).decode(errors="replace")[:300]
                    yield f"\n\n[Tutor error: Ollama returned {resp.status_code}: {body}]"
                    return
                got_text = False
                async for line in resp.aiter_lines():
                    if not line:
                        continue
                    chunk = json.loads(line)
                    if chunk.get("error"):
                        yield f"\n\n[Tutor error: {chunk['error']}]"
                        return
                    text = chunk.get("message", {}).get("content", "")
                    if text:
                        got_text = True
                        yield text
                    if chunk.get("done"):
                        break
                if not got_text:
                    # Seen with thinking mode on: the model spends its turn thinking and says nothing.
                    yield "[The tutor returned an empty reply. Send your message again.]"
    except httpx.ConnectError:
        yield (f"[Tutor offline: cannot reach Ollama at {OLLAMA_URL}. "
               "Start Ollama and make sure the model is pulled.]")
    except httpx.HTTPError as e:
        yield f"\n\n[Tutor error: {e.__class__.__name__}: {e}]"


async def status() -> dict:
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get(f"{OLLAMA_URL}/api/tags")
            names = [m["name"] for m in resp.json().get("models", [])]
    except (httpx.HTTPError, ValueError):
        return {"online": False, "model": TUTOR_MODEL, "model_available": False, "url": OLLAMA_URL}
    return {"online": True, "model": TUTOR_MODEL, "model_available": TUTOR_MODEL in names, "url": OLLAMA_URL}
