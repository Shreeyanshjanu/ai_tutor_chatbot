"""Integration contracts for Streamlit's HTTP client."""

import json

from tutor import config, rag_graph


def test_source_chat_and_quiz(service):
    file = {"file": ("biology.txt", b"Mitochondria produce ATP during cellular respiration.")}
    result = service.post("/documents", files=file)
    assert result.status_code == 201
    did = result.json()["id"]
    assert "ATP" in service.get(f"/documents/{did}/pages/1").json()["content"]
    payload = {"query": "What makes ATP?", "selected_doc_ids": [did], "mode": "TEACHER"}
    events = [json.loads(line) for line in service.post("/chat", json=payload).iter_lines()]
    assert "ATP" in "".join(item.get("text", "") for item in events)
    assert events[-1]["sources"][0]["docId"] == did
    sid = events[-1]["session_id"]
    url = f"/sessions/{sid}"
    assert service.get(url).json()[1]["sources"] == events[-1]["sources"]
    assert service.patch(url, json={"is_pinned": True, "title": "Cells"}).is_success
    chat = service.get("/workspace").json()["sessions"][0]
    assert chat["title"] == "Cells" and chat["is_pinned"]
    assert service.post("/chat", json={**payload, "session_id": sid}).is_success
    assert len(service.get(url).json()) == 4
    quiz = service.post("/quizzes", json={"document_ids": [did]}).json()
    grade = service.post(f"/quizzes/{quiz['quizId']}/submit", json={"answers": [1, 0]})
    assert grade.json()["accuracy"] == 100
    assert service.get("/progress").json()["quizzes_completed"] == 1
    assert service.get("/quizzes").json()[0]["correctCount"] == 2
    assert service.delete(url).is_success
    assert service.get(url).status_code == 404
    assert service.delete(f"/documents/{did}").is_success
    assert not service.get("/workspace").json()["documents"]


def test_settings_and_validation(service, monkeypatch):
    settings = service.get("/settings").json()
    assert "OPENROUTER_API_KEY" not in settings
    assert "offline-only-sentinel" not in service.get("/workspace").text
    invalid = {**settings, "OPENROUTER_API_KEY": "invalid value\nextra=1"}
    response = service.put("/settings", json=invalid)
    assert response.status_code == 422 and "invalid value" not in response.text
    assert service.put("/settings", json={**settings, "CHUNK_OVERLAP": settings["CHUNK_SIZE"]}).status_code == 422
    updates = {}
    monkeypatch.setattr("api.update_env_file", updates.update)
    assert service.put("/settings", json={**settings, "GROQ_API_KEY": ""}).is_success
    assert "GROQ_API_KEY" not in updates and "OPENROUTER_API_KEY" not in updates
    assert service.post("/documents", files={"file": ("bad.exe", b"bad")}).status_code == 422
    assert service.post("/chat", json={"query": " "}).status_code == 422
    assert service.post("/chat", json={"query": "Hi", "session_id": "gone"}).status_code == 404
    monkeypatch.setattr(config.get_settings(), "OPENROUTER_API_KEY", "")
    assert service.post("/chat", json={"query": "Hi"}).status_code == 409


def test_failed_generation_is_not_saved(service, monkeypatch):
    def fail(**kwargs):
        raise RuntimeError("Authentication failed: offline-only-sentinel")

    monkeypatch.setattr(rag_graph, "create_chat_model", fail)
    reply = service.post("/chat", json={"query": "Hi"})
    assert "offline-only-sentinel" not in reply.text
    assert "error" in json.loads(reply.text.splitlines()[-1])
    assert not service.get("/workspace").json()["sessions"]


def test_private_hosted_workspace(service, monkeypatch):
    import api
    import secrets

    monkeypatch.setattr(api, "HOSTED", True)
    monkeypatch.setattr(api, "API_TOKEN", secrets.token_urlsafe(32))
    assert service.get("/health").status_code == 200
    assert service.get("/workspace").status_code == 401
    assert service.get("/settings", headers={"Authorization": "Bearer wrong"}).status_code == 401
    service.headers["Authorization"] = f"Bearer {api.API_TOKEN}"
    assert service.get("/workspace").json()["hosted"] is True
    cfg = service.get("/settings").json()
    assert service.put("/settings", json=cfg).status_code == 403


def test_database_search_and_cleanup(service, monkeypatch):
    from pathlib import Path

    cfg = config.get_settings()
    monkeypatch.setattr(cfg, "EMBEDDING_PROVIDER", "database")
    res = service.post("/documents", files={"file": ("unit.txt", b"Plants use chloroplasts to capture light.")})
    assert res.status_code == 201
    assert not list(Path(cfg.UPLOAD_DIR).glob("*.txt"))
    did = res.json()["id"]
    for question in ["Where are chloroplasts?", "Read this page by page"]:
        text = service.post("/chat", json={"query": question, "selected_doc_ids": [did]}).text
        assert json.loads(text.splitlines()[-1])["sources"][0]["docId"] == did
    assert service.delete(f"/documents/{did}").is_success
