"""Unit tests for the tutor's prompt/message building (no Ollama needed)."""
from types import SimpleNamespace

from app import tutor
from app.models import Difficulty

PROBLEM = SimpleNamespace(
    title="Two Sum (Sorted)",
    difficulty=Difficulty.EASY,
    description="Find two numbers that add to target.",
    hints="Use two pointers.",
    solution_code="def two_sum_sorted(nums, target):\n    return [0, 1]",
)
RUN = {
    "passed": False,
    "output": "",
    "test_results": [
        {"name": "Test 1", "passed": True, "message": "Passed"},
        {"name": "Test 2", "passed": False, "message": "Expected [0, 1], got None"},
    ],
}


def build(mode="coach", history=None, code="x = 1", run=None, action=None):
    return tutor.build_messages(mode, PROBLEM, history or [], code, run, action)


def test_empty_history_opens_with_start_message():
    msgs = build()
    assert msgs[0]["role"] == "system"
    assert msgs[1] == {"role": "user", "content": tutor.START_MESSAGES["coach"]}


def test_reminder_is_last_message_each_turn():
    for mode in ("coach", "interview"):
        msgs = build(mode=mode, history=[{"role": "user", "content": "hi"}])
        assert msgs[-1] == {"role": "system", "content": tutor.TURN_REMINDERS[mode]}


def test_system_prompt_has_problem_code_run_and_private_solution():
    system = build(run=RUN)[0]["content"]
    assert "Two Sum (Sorted) (easy)" in system
    assert "x = 1" in system
    assert "never reveal" in system and "return [0, 1]" in system
    assert "FAIL Test 2 -> Expected [0, 1], got None" in system
    assert "PASS Test 1" in system


def test_modes_use_different_roles():
    assert "DSA coach" in build("coach")[0]["content"]
    assert "conducting a 45-minute coding interview" in build("interview")[0]["content"]


def test_debrief_appends_rubric_and_skips_reminder():
    history = [
        {"role": "user", "content": tutor.START_MESSAGES["interview"]},
        {"role": "assistant", "content": "Tell me your approach."},
        {"role": "user", "content": "Two pointers."},
    ]
    msgs = build("interview", history=history, action="debrief")
    assert "## Verdict" in msgs[0]["content"]
    assert msgs[-1]["role"] == "user" and "debrief" in msgs[-1]["content"]


def test_debrief_ignored_in_coach_mode():
    msgs = build("coach", history=[{"role": "user", "content": "hi"}], action="debrief")
    assert "## Verdict" not in msgs[0]["content"]


def test_history_is_trimmed_and_starts_with_user():
    history = []
    for i in range(60):
        history.append({"role": "user", "content": f"u{i}"})
        history.append({"role": "assistant", "content": f"a{i}"})
    msgs = build(history=history)
    convo = msgs[1:-1]
    assert convo[0]["role"] == "user"
    assert convo[-1]["content"] == "a59"
    assert len(convo) <= tutor.MAX_HISTORY_MESSAGES + 1


def test_empty_messages_are_dropped():
    msgs = build(history=[{"role": "user", "content": "hi"}, {"role": "assistant", "content": ""}])
    assert all(m["content"] for m in msgs)


def test_no_code_and_no_run_placeholders():
    system = build(code="   ")[0]["content"]
    assert "(empty)" in system and "(not run yet)" in system


def test_empty_model_reply_yields_notice(monkeypatch):
    import asyncio
    import json as _json

    import httpx

    def handler(request):
        body = "\n".join(_json.dumps(c) for c in [
            {"message": {"content": "", "thinking": "hmm"}, "done": False},
            {"message": {"content": ""}, "done": True},
        ])
        return httpx.Response(200, text=body)

    real_client = httpx.AsyncClient
    monkeypatch.setattr(tutor.httpx, "AsyncClient",
                        lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw))

    async def collect():
        return "".join([c async for c in tutor.stream_reply([])])

    assert "empty reply" in asyncio.run(collect())
