# Meeting Summary Agent

## Overview

Meeting Summary Agent is a Flask-based AI application that converts meeting transcripts into:

- Meeting Summary
- Action Items
- Owners/Assignees

It uses Google Gemini for text generation and stores generated summaries in SQLite for local history.

---

## Features

- Transcript analysis using Gemini
- Structured output parsing into summary, action items, and owners
- Summary history page backed by SQLite
- Download and copy helpers in UI
- CLI mode for local file-based runs
- GitHub Actions CI (compile checks + unit tests)

---

## Architecture Flow

```text
User Transcript (Web Form)
        |
        v
Flask Route (app.py: /)
        |
        v
Prompt Builder
        |
        v
Gemini API (generate_content)
        |
        v
Output Parser
  |        |        |
  |        |        +--> Owners[]
  |        +-----------> ActionItems[]
  +--------------------> Summary
        |
        v
Save Summary to SQLite (database.py)
        |
        v
Render index.html + history.html
```

---

## Project Structure

```text
meeting-summary-agent/
├── app.py
├── database.py
├── cli_app.py
├── view_db.py
├── requirements.txt
├── Procfile
├── vercel.json
├── templates/
│   ├── index.html
│   └── history.html
├── tests/
│   ├── test_app.py
│   └── test_database.py
├── transcripts/
│   └── sample_meeting.txt
└── outputs/
    └── meeting_summary.txt
```

---

## Setup and Run

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure environment

Create `.env` file in project root:

```env
GEMINI_API_KEY=your_api_key
```

### 3. Run web app

```bash
python app.py
```

Open `http://localhost:5000`.

### 4. Run CLI app (optional)

```bash
python cli_app.py
```

### 5. View DB records (optional)

```bash
python view_db.py
```

---

## Testing

Run unit tests:

```bash
python -m unittest discover -s tests -v
```

Run syntax checks:

```bash
python -m py_compile app.py cli_app.py database.py view_db.py
```

---

## CI/CD

GitHub Actions workflow (`.github/workflows/ci.yml`) runs on every push/PR to `main`:

- Install dependencies
- Compile Python files
- Run unit tests

---

## Deployment

- Vercel config: `vercel.json`
- Procfile target: `web: gunicorn app:app`

---

## Known Limitations

- SQLite is best for local/single-instance usage; history persistence can be limited on serverless platforms.
- Parser depends on model output section format; unexpected formats may reduce action-item/owner extraction quality.
- No authentication or user-specific data separation.
- No file upload support yet (transcript is pasted manually).

---

## Next Roadmap

- Enforce strict JSON output from model for more reliable parsing
- Move storage from SQLite to PostgreSQL for production
- Add authentication and per-user history
- Add transcript file upload and export to PDF
- Add analytics dashboard for meeting trends
- Add integration tests for full web flow

---

## Screenshots

### Meeting Agent

![Meeting agent](screenshots/meeting-agent-demo.png)

### Saved Output

![Saved output](screenshots/saved-output.png)

### Database Records

![Database](screenshots/db-meeting-summaries.png)

### History Page

![History](screenshots/history.png)

---

## Learning Outcomes

- Built an end-to-end AI-powered web application
- Integrated Gemini API with Flask
- Implemented structured parsing from model output to UI sections
- Added persistence and history using SQLite
- Set up automated CI checks and unit testing

