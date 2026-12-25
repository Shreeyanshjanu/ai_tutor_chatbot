<p align="center">
  <a href="https://orbit-ai-tutor-shreeyansh.streamlit.app/" title="Launch Orbit AI Tutor">
    <img src="docs/orbit-cover.svg" width="100%" alt="Orbit AI Tutor · Study from your own notes">
  </a>
</p>

<h1 align="center">Orbit AI Tutor</h1>

<p align="center">Ask a question about your notes, check the cited page, then practice with a quiz.</p>

<p align="center">
  <a href="https://orbit-ai-tutor-shreeyansh.streamlit.app/" title="Open the Streamlit workspace"><img src="docs/links/launch.svg" width="178" alt="Open Orbit"></a>
  <a href="https://orbit-ai-tutor-api.onrender.com/docs" title="Explore the FastAPI routes"><img src="docs/links/api.svg" width="158" alt="API documentation"></a>
  <a href="https://orbit-ai-tutor-api.onrender.com/health" title="Check whether the Render service is ready"><img src="docs/links/health.svg" width="174" alt="Check API health"></a>
</p>

<p align="center">
  <a href="#screen-tour">Screen tour</a> ·
  <a href="#study-modes">Study modes</a> ·
  <a href="#how-it-works">Architecture</a> ·
  <a href="#run-locally">Run locally</a> ·
  <a href="#cloud-setup">Cloud setup</a> ·
  <a href="#tests">Tests</a>
</p>

## Live workspace

**[Open Orbit on Streamlit](https://orbit-ai-tutor-shreeyansh.streamlit.app/)** with an invited account. The code is public, but the study workspace is private. If Streamlit says “You do not have access,” sign in with the invited account or [run your own copy](#run-locally).

The [FastAPI documentation](https://orbit-ai-tutor-api.onrender.com/docs) and [health check](https://orbit-ai-tutor-api.onrender.com/health) are public. The backend may take a few minutes to wake up. Once the health check returns `{"status":"ok"}`, select **Retry** in the app.

## Screen tour

[![Orbit home screen with quick actions for uploading notes, creating a quiz and revising](docs/screens/home.png)](docs/screens/home.png)

Select a screenshot to open the full-size image. The examples use a sample biology note and simulated tutor replies.

| [Tutor chat](docs/screens/chat.png) | [Practice quiz](docs/screens/quiz.png) |
| --- | --- |
| [![A question about cellular respiration with a page citation](docs/screens/chat.png)](docs/screens/chat.png) | [![Question, selected answer and explanation](docs/screens/quiz.png)](docs/screens/quiz.png) |
| Choose the material, ask a question, then open a source page. | Check each answer and review the explanation before moving on. |

<details>
<summary><b>Progress and mobile screenshots</b></summary>

<p align="center">
<a href="docs/screens/progress.png"><img src="docs/screens/progress.png" width="72%" alt="Quiz performance and topic confidence"></a>
<a href="docs/screens/mobile.png"><img src="docs/screens/mobile.png" width="21%" alt="Phone layout"></a>
</p>
</details>

## Study modes

Select a mode to see what it does and try a prompt. Upload a PDF, DOCX or TXT file under **Documents** first if your question depends on the material. Scanned pages need a text layer.

<details>
<summary><b>Normal</b> · Plan a session</summary>

Use this for planning and general questions. Choose your documents explicitly when asking about a particular file.

> I have 45 minutes to study cell biology. Build a plan with time for a short recall exercise.
</details>

<details>
<summary><b>Teacher</b> · Understand a concept</summary>

Ask for a guided explanation and follow-up questions. Open a citation under the answer to check the passage.

> Explain how ATP synthase works using one analogy. Then ask me to explain it back.
</details>

<details>
<summary><b>Revision</b> · Review before class</summary>

Turn a chapter into short notes, a list of comparisons or a fact sheet.

> Summarize cellular respiration in five points. Highlight the two steps I am most likely to confuse.
</details>

<details>
<summary><b>Exam</b> · Test your reasoning</summary>

Practice one question at a time. The tutor adapts the difficulty based on recent answers.

> Ask one application question about ATP production. Wait for my answer before explaining the solution.
</details>

Teacher, Revision and Exam use all indexed materials when no files are selected. To limit the scope, choose specific documents in **Tutor chat**.

## How it works

Select a logo to jump to its implementation or deployment guide.

<p align="center">
  <a href="frontend/streamlit_app.py" title="Community Cloud entry point"><img src="docs/links/streamlit.svg" width="102" alt="Streamlit: Community Cloud entry point"></a>
  <a href="api.py" title="API routes"><img src="docs/links/fastapi.svg" width="102" alt="FastAPI: API routes"></a>
  <a href="tutor/database.py" title="PostgreSQL connection and private schema"><img src="docs/links/supabase.svg" width="102" alt="Supabase: PostgreSQL connection and private schema"></a>
  <a href="#cloud-setup" title="Deploy the backend"><img src="docs/links/render.svg" width="102" alt="Render: Deploy the backend"></a>
  <a href="run.py" title="Run both services locally"><img src="docs/links/python.svg" width="102" alt="Python: Run both services locally"></a>
  <a href="tutor/llm.py" title="Model provider integrations"><img src="docs/links/langchain.svg" width="102" alt="LangChain: Model provider integrations"></a>
  <a href="tutor/rag_graph.py" title="Document retrieval and answer generation"><img src="docs/links/langgraph.svg" width="102" alt="LangGraph: Document retrieval and answer generation"></a>
</p>

```mermaid
flowchart LR
    A["Student"] --> U["Streamlit Community Cloud"]
    U -->|"HTTPS + service token"| F["FastAPI on Render"]
    F --> G["Tutor and quiz workflows"]
    G --> M["OpenRouter or Groq"]
    F --> S[("Supabase PostgreSQL")]
    S -->|"Ranked passages"| G
    G -->|"Text and citations"| F
    F -->|"NDJSON stream"| U
    classDef mint fill:#173e44,stroke:#84ecd3,color:#ffffff
    class U,F,S mint
```

<details>
<summary><b>Follow one document question through the API</b></summary>

```mermaid
sequenceDiagram
    actor Student
    participant UI as Streamlit
    participant API as FastAPI
    participant DB as Study database
    participant Model as Model provider
    Student->>UI: Attach notes and ask a question
    UI->>API: POST /documents
    API->>DB: Save page-numbered passages
    UI->>API: POST /chat with selected document IDs
    API->>DB: Retrieve passages and recent context
    DB-->>API: Text, file names and page numbers
    API->>Model: Prompt with relevant excerpts
    Model-->>API: Response tokens
    API-->>UI: Stream text deltas
    API->>DB: Save completed turn and citations
    Student->>UI: Open a page citation
    UI->>API: GET /documents/{id}/pages/{page}
    API-->>UI: Indexed page text
```
</details>

| Component | Local workstation | Hosted configuration |
| --- | --- | --- |
| [Interface](app.py) | Streamlit | [Community Cloud entry point](frontend/streamlit_app.py) |
| [Service](api.py) | Loopback FastAPI | Render Web Service with bearer authentication |
| [Storage](tutor/database.py) | SQLite and local uploads | Private `orbit` schema on Supabase PostgreSQL |
| [Retrieval](tutor/rag_graph.py) | Qdrant vector similarity | PostgreSQL full-text ranking, exact course lookups and sequential pages |
| [Quizzes](tutor/quiz_graph.py) | Generated from selected passages | Same quiz and scoring workflow |

## Run locally

Use Python 3.11 or newer. The local environment was tested with Python 3.13.1. Open a terminal at the repo root.

<details open>
<summary><b>Windows · PowerShell</b></summary>

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe run.py
```
</details>

<details>
<summary><b>macOS or Linux</b></summary>

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
test -f .env || cp .env.example .env
.venv/bin/python run.py
```
</details>

Open [the local workspace](http://127.0.0.1:8501) or [the local API docs](http://127.0.0.1:8000/docs). Add an OpenRouter or Groq key in **Settings** or your private `.env`. Auto mode prefers OpenRouter. The first local upload may download the embedding model. Press Ctrl+C to stop both services.

## Cloud setup

This is a **single private workspace**. Keep the Streamlit app private and restrict its viewers. The server token authenticates the frontend to the API, not individual students.

1. **Supabase:** Create an isolated PostgreSQL project. Provision a role with usage and create privileges in the private `orbit` schema. Use the session pooler with TLS. Do not expose the schema through the public Data API.
2. **Render:** Set `DATABASE_URL`, `ORBIT_API_TOKEN` (at least 32 random characters), a provider key, and `EMBEDDING_PROVIDER=database`. Use `/health` as the health check. The existing-image route below works without giving Render repository access. If Git access is available, the [Blueprint](render.yaml) is an alternative.
3. **Streamlit:** Select `main` and `frontend/streamlit_app.py`. Set the app visibility to private before using it for study data. In the app's private secrets, set `ORBIT_API_URL` to the verified Render HTTPS origin and `ORBIT_API_TOKEN` to the same service token. Database credentials and provider keys belong only on Render.
4. **Verify:** Check that `/health` returns 200, that unauthenticated `/workspace` returns 401, and that the private UI can open the library and follow a citation.

Cloud uploads are parsed and removed from the worker after indexing. Extracted text, chat history, quiz results and topic progress persist in PostgreSQL. Provider requests can include prompts and related excerpts. Local data is not migrated automatically.

<details>
<summary><b>Release a backend update without connecting GitHub to Render</b></summary>

This path uses the official `docker.io/library/python:3.13-slim` image. The release archive contains only the committed API source and its dependencies list. It excludes Git history, credentials and student data.

1. Run the tests and commit the backend changes. Set `DATABASE_URL` securely in your local shell for a role with access to the `orbit` schema.
2. Install `psycopg[binary]` and run `python deploy/release.py`. The [release helper](deploy/release.py) includes only `api.py`, `tutor/*.py` and `requirements-render.txt`. It verifies the bytes read back from PostgreSQL.
3. Mount [orbit_boot.py](deploy/orbit_boot.py) on Render as a secret file named `orbit_boot.py`. Set the Docker command to the command printed by the release helper. Keep the release digest in Render, not in the database connection string.
4. Deploy and check the health and authentication responses. The startup script verifies the pinned checksum before unpacking. A cold start includes dependency installation. A GitHub push alone does not change the running API.

To roll back, select the previous verified release digest and redeploy. Do not use this to roll back database changes.
</details>

## Tests

Run `python -m pytest -q` in the activated local environment. The [test suite](tests/) covers isolated databases, retrieval, chat streaming, citations, quiz grading, settings validation, protected routes and Streamlit navigation without using a live model.

## Project origin

Adapted from [agentic_ai_pdf_rag](https://github.com/Shreeyanshjanu/agentic_ai_pdf_rag), based on [adaptive-ai-tutor](https://github.com/Harshit1676/adaptive-ai-tutor). The Streamlit and FastAPI layers use separate dependencies for cloud deployment and a shared Python launcher locally.

Technology marks from [Simple Icons](https://simpleicons.org/) link to the relevant project files. The Orbit artwork uses the same illustration as the [Streamlit theme](ui/theme.py).

<p align="center">
  <a href="https://orbit-ai-tutor-shreeyansh.streamlit.app/"><img src="docs/orbit.svg" width="44" alt="Launch Orbit"></a><br>
  <a href="#orbit-ai-tutor">Back to top</a> · <a href="https://orbit-ai-tutor-shreeyansh.streamlit.app/">Open Orbit</a>
</p>
