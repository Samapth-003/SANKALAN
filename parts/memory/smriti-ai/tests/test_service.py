import json
import socket
import threading
import time
import urllib.request

import pytest
import uvicorn
from conftest import story
from fastapi.testclient import TestClient

from smriti import NotFound, tokens
from smriti.cli import main
from smriti.client import Refused, SmritiClient, Unavailable
from smriti.server import MAX_BYTES, create_app

TEXT = "Kaveri Steel appoints Arjun Rao as CEO from 1 June 2026."


@pytest.fixture
def api(smriti):
    return TestClient(create_app(smriti, ("testserver",)))


def headers(smriti, namespace="alpha", agent="one", role="writer"):
    return {"Authorization": f"Bearer {tokens.create(smriti, namespace, agent, role)}"}


def test_every_call_but_health_needs_a_token(api):
    schema = api.get("/openapi.json").json()
    checked = 0
    for path, methods in schema["paths"].items():
        for method in methods:
            if path == "/v1/health":
                continue
            answer = api.request(method, path.replace("{memory_id}", "x").replace("{session}", "x"), content=b"{}")
            assert answer.status_code in (401, 422), (method, path)
            assert api.request(method, path, content=b"{}", headers={"Authorization": "Bearer wrong"}).status_code in (401, 422)
            checked += 1
    assert checked >= 20
    assert api.get("/v1/stats").status_code == api.delete("/v1/namespace").status_code == 401
    assert api.post("/v1/search", json={"query": "x"}).status_code == 401
    assert api.get("/v1/health").json()["status"] == "ok"


def test_tenants_and_roles(api, smriti):
    alpha, beta = headers(smriti), headers(smriti, "beta")
    reader, owner = headers(smriti, agent="r", role="reader"), headers(smriti, agent="o", role="owner")
    made = api.post("/v1/memories", json={"content": TEXT}, headers=alpha)
    assert made.status_code == 201
    memory_id = made.json()["memory"]["id"]
    question = {"query": "Who is the CEO of Kaveri Steel?"}
    assert api.post("/v1/search", json=question, headers=reader).json()["answers"][0]["values"][0]["value"] == "Arjun Rao"
    assert api.post("/v1/search", json=question, headers=beta).json()["hits"] == []
    assert api.get(f"/v1/memories/{memory_id}", headers=beta).status_code == 404
    assert api.delete(f"/v1/memories/{memory_id}", headers=beta).status_code == 404
    assert api.delete(f"/v1/memories/{memory_id}", headers=reader).status_code == 403
    assert api.get("/v1/audit", headers=alpha).status_code == 403
    assert api.get("/v1/audit", headers=owner).json()
    assert api.delete("/v1/namespace", headers=owner).json() == {"erased": 1}


def test_the_whole_life_of_a_memory(api, smriti):
    h = headers(smriti)
    m = api.post("/v1/memories", json={"content": TEXT, "key": "k"}, headers=h).json()["memory"]
    path = f"/v1/memories/{m['id']}"
    assert api.patch(path, json={"changes": {"importance": 0.9}}, headers=h).json()["memory"]["version"] == 2
    assert api.patch(path, json={"changes": {"importance": 9}}, headers=h).status_code == 422
    assert len(api.get(path + "/versions", headers=h).json()) == 2
    assert api.post(path + "/verification", json={"status": "verified"}, headers=h).json()["verification"] == "verified"
    assert api.get("/v1/memories", params={"key": "k"}, headers=h).json()[0]["id"] == m["id"]
    assert len(api.get("/v1/memories", headers=h).json()) == 1
    assert api.get("/v1/timeline", params={"subject": "Kaveri Steel"}, headers=h).json()[0]["intervals"]
    assert api.get("/v1/related", params={"name": "Arjun Rao"}, headers=h).json()
    assert api.get("/v1/conflicts", headers=h).json() == []
    assert api.post("/v1/context", json={"query": "Kaveri"}, headers=h).json()["memory_ids"] == [m["id"]]
    assert api.post("/v1/consolidate", headers=h | {"Content-Length": "0"}).status_code == 200
    assert api.get("/v1/stats", headers=h).json()["versions"] == 2
    assert api.delete("/v1/sessions/s", headers=h).json() == {"erased": 0}
    assert api.delete(path, headers=h).json() == [m["id"]]
    assert api.get(path, headers=h).status_code == 404


def test_limits(api, smriti):
    h = headers(smriti)
    assert api.post("/v1/memories", content=b" " * (MAX_BYTES + 1), headers=h).status_code == 413
    assert api.post("/v1/memories", content=iter([b"{}"]), headers=h).status_code == 411
    assert api.get("/v1/health", headers={"Host": "evil.example"}).status_code == 400


def test_a_token_is_stored_as_a_hash_and_can_be_revoked(smriti, tmp_path):
    token = tokens.create(smriti, "alpha", "one", "writer")
    assert token.encode() not in b"".join(p.read_bytes() for p in tmp_path.glob("memory.db*"))
    newer = tokens.create(smriti, "alpha", "one", "reader")
    assert tokens.check(smriti, token) is None and tokens.check(smriti, newer).role == "reader"
    assert tokens.revoke(smriti, "alpha", "one") and tokens.check(smriti, newer) is None


@pytest.fixture
def service(smriti):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(create_app(smriti), port=port, log_level="error"))
    thread = threading.Thread(target=server.run)
    thread.start()
    while not server.started:
        time.sleep(0.01)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join()


def test_client_over_a_real_connection(service, smriti, monkeypatch):
    client = SmritiClient(service, tokens.create(smriti, "alpha", "one", "writer"))
    stored = client.remember(story(TEXT, "2026-05-01", key="https://x.in/a?b=1&c=ä"))
    assert client.by_key("https://x.in/a?b=1&c=ä").id == client.get(stored.memory.id).id
    assert client.search("Who is the CEO of Kaveri Steel?").answers[0].values[0].value == "Arjun Rao"
    assert client.timeline("Kaveri Steel", "chief_executive")[0].intervals
    assert client.verify(stored.memory.id, "verified").verification == "verified"
    assert client.context("Kaveri").memory_ids and client.conflicts() == []
    procedure = client.remember("Read the RBI feed", category="procedural").memory
    assert client.record_attempt(procedure.id, True).tried == 1
    assert client.procedures("read RBI feed")[0].succeeded == 1
    assert client.forget(stored.memory.id) == [stored.memory.id]
    with pytest.raises(NotFound):
        client.get(stored.memory.id)
    with pytest.raises(Refused):
        SmritiClient(service, "wrong").conflicts()

    real, lost = client._open, []

    def answer_gets_lost(*args, **kwargs):
        answer = real(*args, **kwargs)
        if not lost:
            lost.append(answer.read())
            raise ConnectionResetError("lost")
        return answer

    monkeypatch.setattr(client, "_open", answer_gets_lost)
    assert client.remember("Sent twice, stored once.").outcome == "unchanged"
    assert smriti.space("alpha", "one").stats().memories == 2


def test_client_without_a_service():
    with pytest.raises(ValueError, match="https"):
        SmritiClient("http://memory.example")
    with pytest.raises(Unavailable):
        SmritiClient("http://127.0.0.1:9", tries=1).conflicts()


def test_command_line(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("SMRITI_DB", str(tmp_path / "m.db"))
    monkeypatch.chdir(tmp_path)

    def run(*args, code=0):
        assert main(args) == code
        return capsys.readouterr()

    stored = json.loads(run("add", TEXT, "--published", "2026-05-01T09:00+05:30", "--source", "x").out)
    assert json.loads(run("search", "CEO of Kaveri Steel").out)["answers"][0]["values"]
    assert json.loads(run("context", "Kaveri", "--known-at", "2020-01-01").out)["memory_ids"] == []
    assert "Arjun Rao from 2026-06-01" in run("search", "Who is the CEO of Kaveri Steel?", "--plain").out
    assert "not known" in run("search", "CEO of Kaveri Steel in 2020", "--plain").out
    for command in ("conflicts", "consolidate", "stats", "audit"):
        json.loads(run(command).out)
    assert json.loads(run("timeline", "Kaveri Steel").out)
    assert run("token", "create").out.startswith("smriti_")
    assert json.loads(run("token", "list").out)[0]["role"] == "writer"
    run("token", "revoke")
    assert "no such token" in run("token", "revoke", code=1).err
    assert "encryption" in run("serve", "--host", "0.0.0.0", code=1).err
    json.loads(run("forget", stored["memory"]["id"]).out)
    assert "No such memory" in run("forget", "x", code=1).err
    item = {"url": "https://a.in/1", "title": "T", "summary": "S", "published": None, "found": "2026-12-25T00:00:00+00:00", "source": "f"}
    (tmp_path / "state.json").write_text(json.dumps({"items": [item]}))
    assert json.loads(run("import", "sankalan", "state.json").out)["created"] == 1
    assert json.loads(run("import", "sankalan", "state.json").out)["unchanged"] == 1
    run("import", "sankalan", "absent.json", code=1)
    assert urllib.request
