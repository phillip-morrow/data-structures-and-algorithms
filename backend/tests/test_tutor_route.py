"""The /tutor endpoint streams the model's text; DB and Ollama are faked."""
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app import tutor
from app.database import get_db
from app.main import app
from tests.test_tutor import PROBLEM


class FakeResult:
    def __init__(self, obj):
        self.obj = obj

    def scalars(self):
        return SimpleNamespace(first=lambda: self.obj)


class FakeDB:
    def __init__(self, obj):
        self.obj = obj

    async def execute(self, _):
        return FakeResult(self.obj)


def client_with(problem, monkeypatch, captured):
    async def fake_stream(messages):
        captured.append(messages)
        for piece in ["**Step 1", " - Understand**", " What is the input?"]:
            yield piece

    monkeypatch.setattr(tutor, "stream_reply", fake_stream)
    app.dependency_overrides[get_db] = lambda: FakeDB(problem)
    return TestClient(app)  # no `with`: skips the lifespan, so no Postgres needed


def test_tutor_streams_reply(monkeypatch):
    captured = []
    client = client_with(PROBLEM, monkeypatch, captured)
    resp = client.post("/api/problems/two-sum-sorted/tutor",
                       json={"mode": "coach", "messages": [], "code": "pass", "action": "start"})
    assert resp.status_code == 200
    assert resp.text == "**Step 1 - Understand** What is the input?"
    assert "pass" in captured[0][0]["content"]
    app.dependency_overrides.clear()


def test_tutor_404_and_bad_mode(monkeypatch):
    client = client_with(None, monkeypatch, [])
    assert client.post("/api/problems/nope/tutor", json={"mode": "coach"}).status_code == 404
    assert client.post("/api/problems/nope/tutor", json={"mode": "teacher"}).status_code == 422
    app.dependency_overrides.clear()
