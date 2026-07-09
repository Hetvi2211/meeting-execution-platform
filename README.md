# Meeting Execution Platform

A Flask-based meeting intelligence application that converts transcripts into structured execution artifacts and tracks follow-through across meetings.

## Overview

This app helps teams move from meeting discussion to execution by generating and storing:
- Summary
- Action items
- Owners and responsibilities
- Decisions
- Risks
- Blockers
- Follow-up message draft

It also supports task lifecycle updates, workspace-aware history, insights analytics, and Slack push.

## Key Features

- AI transcript analysis using Google Gemini
- Structured JSON-first parsing with legacy fallback handling
- Login and registration (single auth page)
- Role + workspace-aware access control (`admin`, `member`)
- Carry-forward unresolved tasks into new summary runs
- Meeting history with search, filter, sort, and pagination
- Action item lifecycle tracking (`Open`, `In Progress`, `Done`, `Blocked`)
- Follow-up message generation and `.txt` download
- Slack incoming-webhook push with integration logs
- Insights dashboard (completion rate, workload, recurring blockers)
- CI on GitHub Actions (compile + unit tests)

## End-to-End Workflow

```text
Login
  ->
Paste transcript on Home
  ->
Select carry-forward unresolved tasks (optional)
  ->
Generate structured summary via Gemini
  ->
Persist meeting + tasks + owners + risks/blockers in SQLite
  ->
Review and update tasks in Meeting Detail
  ->
Push follow-up to Slack (optional)
  ->
Track trends in Insights
```

## Architecture Flow

```text
User Input (Transcript + Carry IDs)
        |
        v
Flask Route: POST /
        |
        v
Prompt Builder (schema + rules + context)
        |
        v
Gemini generate_content()
        |
        v
Structured Parser + Normalizer
        |
        v
SQLite persistence (meetings + related tables)
        |
        v
UI render (Home/History/Detail/Insights)
        |
        +--> Optional Slack push + integration logs
```

## Tech Stack

- Backend: Python, Flask
- Frontend: Jinja templates, HTML, CSS, Vanilla JS
- Database: SQLite
- AI: Google Gemini (`google-generativeai`)
- Auth/Security: Flask sessions, CSRF token validation, Werkzeug password hashing
- Deployment: Gunicorn (`Procfile`), Vercel Python (`vercel.json`)
- CI: GitHub Actions
- Testing: Python `unittest`

## Project Structure

```text
meeting-execution-platform/
├── app.py
├── database.py
├── cli_app.py
├── view_db.py
├── requirements.txt
├── Procfile
├── vercel.json
├── PROJECT_DEEP_DIVE.md
├── templates/
│   ├── index.html
│   ├── history.html
│   ├── meeting_detail.html
│   ├── insights.html
│   ├── login.html
│   └── base.html
├── tests/
│   ├── test_app.py
│   └── test_database.py
├── transcripts/
│   └── sample_meeting.txt
├── outputs/
│   └── meeting_summary.txt
└── screenshots/
```

## API/Route Map

| Method | Endpoint | Purpose |
|---|---|---|
| GET, POST | `/login` | login/register handling |
| GET | `/logout` | end session |
| GET, POST | `/` | home + summary generation |
| GET | `/history` | meeting history and filters |
| GET | `/meeting/<id>` | meeting detail |
| POST | `/action-item/<id>/status` | update task status |
| POST | `/meeting/<id>/push/<platform>` | push to integration (Slack) |
| GET | `/meeting/<id>/followup.txt` | download follow-up text |
| GET | `/insights` | dashboard metrics |

## Setup and Run

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure environment

Create `.env` at project root.

Minimum required:

```env
GEMINI_API_KEY=your_gemini_api_key
SECRET_KEY=replace-with-random-secret
DEFAULT_ADMIN_USERNAME=admin
DEFAULT_ADMIN_PASSWORD=change-this
DEFAULT_WORKSPACE_NAME=Default
SLACK_WEBHOOK_URL=https://hooks.slack.com/services/XXX/YYY/ZZZ
```

Optional settings:

```env
GEMINI_MODEL=gemini-2.5-flash
MEETING_DB_PATH=meeting_summaries.db
LOG_LEVEL=INFO
SESSION_HOURS=12
SESSION_COOKIE_SECURE=0
LOGIN_MAX_ATTEMPTS=5
LOGIN_LOCKOUT_SECONDS=900
```

### 3. Run web app

```bash
python app.py
```

Open: `http://localhost:5000`

### 4. Optional CLI mode

```bash
python cli_app.py
```

### 5. Optional DB viewer

```bash
python view_db.py
```

## Testing

Run all tests:

```bash
python -m unittest discover -s tests -v
```

Run compile checks:

```bash
python -m py_compile app.py cli_app.py database.py view_db.py
```

## CI/CD

GitHub Actions workflow (`.github/workflows/ci.yml`) runs on push/PR to `main`:
- Install dependencies
- Compile Python files
- Run unit tests

## Deployment

- Procfile target: `web: gunicorn app:app`
- Vercel config: `vercel.json`

## Security Notes

- CSRF validation is enforced for POST requests.
- Passwords are hashed using Werkzeug.
- Session-based auth is used.
- Brute-force mitigation is present via login lockout counters.
- Do not commit `.env` or database files.

## Known Limitations

- Transcript input is manual text paste (no built-in audio/file upload in web flow yet).
- Gemini output quality depends on transcript quality and prompt adherence.
- SQLite is suitable for local/single-instance usage, not high-scale multi-instance production.
- No background queue for long-running AI jobs or retries.

## Current Roadmap

- Add transcript file/audio ingestion flow
- Improve structured parsing robustness and validation
- Introduce production-grade DB option (PostgreSQL)
- Add richer Slack formatting (blocks)
- Expand automated test coverage (including end-to-end)

## Screenshots (Current UI Walkthrough)

### 1) Home Overview

![Home Overview](screenshots/home-overview.png)

### 2) Transcript Input + Carry Forward Tasks

![Home Input and Carry Forward](screenshots/home-input-carry-forward.png)

### 3) History with Filters and Pagination

![History Filters and List](screenshots/history-filters-list.png)

### 4) Meeting Detail + Action Lifecycle + Slack Integration

![Meeting Detail Lifecycle](screenshots/meeting-detail-lifecycle.png)

### 5) Follow-up Message + Transcript Traceability

![Meeting Detail Followup and Transcript](screenshots/meeting-detail-followup-transcript.png)

### 6) Insights Dashboard

![Insights Dashboard](screenshots/insights-dashboard.png)

## Legacy Screenshots

The project also contains older screenshots in `screenshots/` from earlier iterations.

## Learning Outcomes

- Built a full-stack AI workflow app using Flask + Gemini
- Implemented structured extraction and persistence pipeline
- Added execution lifecycle tracking beyond summary generation
- Integrated Slack notification path with delivery logs
- Set up CI quality checks and unit testing
