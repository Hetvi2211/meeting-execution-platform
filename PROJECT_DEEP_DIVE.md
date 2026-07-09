# Project Deep Dive: Meeting Summary Agent

Generated on: 2026-07-09
Repository root: `/home/groovy/Downloads/meeting-summary-agent-main`
Source-of-truth policy: this document is based on code and config currently in the repo, with README and notes used as secondary context.

## 1. Project Overview

### What is this project?
Meeting Summary Agent is a Flask-based web application that turns raw meeting transcripts into structured, trackable meeting intelligence:
- Summary
- Action items
- Owners/responsibilities
- Decisions
- Risks
- Blockers
- Follow-up draft

It also supports meeting history, action lifecycle updates, insights, and Slack push.

### Why was it built?
It was originally built to solve summary history persistence in a capstone context, then expanded into a broader execution-tracking workflow.

### What problem does it solve?
It closes the post-meeting execution gap:
- Converts unstructured discussion into structured outputs.
- Preserves accountability (owner, status, due date).
- Carries unresolved tasks into future meetings.
- Shares follow-up in Slack.

### Who are the users?
- Team members
- Project managers
- Team leads
- Operations coordinators

### Who are the stakeholders?
- Product/project owner
- Engineering/development team
- Delivery/operations stakeholders
- Internal users relying on meeting follow-through

### Internal tool or customer-facing product?
Current implementation and workflow suggest an internal productivity tool.

### Main features
- Login/register with workspace context
- Transcript-to-structured intelligence using Gemini
- Save and browse meeting history with filters and pagination
- Carry-forward unresolved tasks
- Update action-item status from meeting detail
- Insights dashboard
- Download follow-up as `.txt`
- Push follow-up to Slack via webhook
- Log integration success/failure

### Future plans
Roadmap signals (README and current gaps):
- PostgreSQL migration for production scaling
- File upload support for transcripts
- Export formats (for example PDF)
- Better integration tests and production readiness improvements

### What is currently under development?
Recent changes indicate active Slack integration hardening (valid payload and webhook validation). Documentation is lagging behind code in some areas.

## 2. Business Understanding

### Why does the company/team need this project?
To improve meeting-to-execution reliability and reduce manual note synthesis effort.

### How does it make money?
No direct monetization logic exists in the codebase. Value is operational productivity and execution quality.

### What business process does it improve?
Meeting operations process:
- Capture
- Summarize
- Assign
- Track
- Communicate

### Who requested this project?
Original scope is capstone-style user-story driven (history persistence first). No explicit enterprise requester metadata in repo.

### What happens if it stops working?
- Loss of structured meeting capture
- No reliable action-item continuity
- No Slack follow-up automation
- Reduced visibility into overdue work and blockers

## 3. User Flow

### What does a user do first?
Open `/login` and authenticate or create an account.

### Complete workflow
1. Login (`/login`)
2. Home (`/`) and paste transcript
3. Optionally select carry-forward unresolved tasks
4. Generate summary
5. Meeting is saved with structured sections
6. Open meeting detail from Home or History
7. Update action item statuses
8. Download follow-up and/or send to Slack
9. Review trends in Insights (`/insights`)

### All screens/pages
- `/login` (login + register modes)
- `/` (generation page)
- `/history` (meeting list)
- `/meeting/<id>` (meeting detail)
- `/insights` (dashboard)
- `/meeting/<id>/followup.txt` (file download endpoint)

### What happens after login?
- Session is created.
- CSRF token initialized.
- Redirect to safe `next` URL if valid, else home.

### User roles
- `admin`
- `member`

### Role permissions
- All main routes require login.
- Workspace-based visibility by default.
- Admin with `workspace_id = NULL` has all-workspace access.

### Most common journey
1. Login
2. Generate summary from transcript
3. Open meeting detail
4. Update statuses
5. Send to Slack

## 4. Tech Stack

### Frontend
- Jinja2 server-rendered HTML templates
- Vanilla JavaScript
- In-template CSS (modern UI styles)

### Backend
- Flask
- Python

### Database
- SQLite (`meeting_summaries.db` by default)

### Cloud/deployment
- Gunicorn process model (`Procfile`)
- Vercel Python deployment config (`vercel.json`)

### Storage
- SQLite DB for app data
- Local filesystem for CLI sample input/output

### Authentication method
- Session cookie auth (`Flask session`)
- Password hashing via Werkzeug

### Third-party integrations
- Google Gemini (`google-generativeai`)
- Slack incoming webhook

## 5. Project Structure

### Why folders/files exist
- `app.py`: HTTP routes, AI orchestration, auth/session, integration send logic
- `database.py`: schema init and all DB operations
- `templates/`: all UI screens
- `tests/`: unit and route/integration-style tests
- `cli_app.py`: legacy CLI flow
- `view_db.py`: DB inspection utility
- `.github/workflows/ci.yml`: CI checks
- `transcripts/` and `outputs/`: sample CLI data path

### Responsibilities by folder
- `templates/`: UI layer
- `tests/`: verification layer
- `.github/workflows/`: automation layer
- `static/`: legacy assets (currently unused by active templates)

### Where business logic lives
- Core flow logic: `app.py`
- Persistence and query logic: `database.py`

### Where UI lives
- `templates/*.html`

### Where APIs/controllers live
- Flask route functions in `app.py`

### Utilities/configuration
- Utility scripts: `cli_app.py`, `view_db.py`
- Config: `.env`, `Procfile`, `vercel.json`, `runtime.txt`

### Which folder should I never modify?
- Do not edit runtime artifacts casually: `.venv/`, `__pycache__/`, generated `.db` files unless intended.
- Treat legacy docs and static files as refactor targets only with validation.

## 6. Running the Project

### Local run
1. Install dependencies:
```bash
pip install -r requirements.txt
```
2. Set environment variables in `.env`.
3. Start app:
```bash
python3 app.py
```
4. Open `http://127.0.0.1:5000`.

### Required software
- Python 3.10+ (CI uses 3.12)
- pip

### Required environment variables
- `GEMINI_API_KEY`
- `SECRET_KEY`
- `DEFAULT_ADMIN_USERNAME`
- `DEFAULT_ADMIN_PASSWORD`
- `DEFAULT_WORKSPACE_NAME`
- `SLACK_WEBHOOK_URL`

### Optional environment variables
- `GEMINI_MODEL`
- `LOG_LEVEL`
- `MEETING_DB_PATH`
- `SESSION_COOKIE_SECURE`
- `SESSION_HOURS`
- `LOGIN_MAX_ATTEMPTS`
- `LOGIN_LOCKOUT_SECONDS`

### Build
No compile/build pipeline beyond interpreter-level compile checks.

### Test
```bash
python3 -m unittest discover -s tests -q
```
Current state in this repo snapshot: 14 tests passing.

### Deploy
- Gunicorn target: `web: gunicorn app:app`
- Vercel route to `app.py`

## 7. Architecture

### Style classification
- Monolith: Yes
- Microservices: No
- Client-server: Yes
- Event-driven: No
- Serverless: Optional deployment target on Vercel
- MVC-like: Yes, pragmatic Flask MVC-style split
- Clean Architecture: Not strict

### Practical architecture
- HTTP controller + orchestration in `app.py`
- Persistence and data access in `database.py`
- Server-rendered presentation in `templates/`

## 8. Frontend Questions

### Where does app start?
Browser starts at `/login` or `/` depending on session state.

### How routing works
Browser navigation and HTML form actions mapped to Flask routes.

### How pages are connected
Header nav + action links + form redirects.

### State management
- Server-side render context for business state
- Local JS only for UI behavior (theme, counters, button state)

### Where API calls are made
Traditional form POST/GET submissions from templates.

### Form handling
- Native forms with hidden CSRF token
- Server-side validation and flash messaging

### Validation
- HTML constraints (`required`, `maxlength`)
- Server checks for auth fields, statuses, priorities, transcript presence

### Error display
- Flash messages per page

## 9. Backend Questions

### Request lifecycle
1. Request reaches Flask route.
2. `login_required` and CSRF checks apply where relevant.
3. Route invokes app/database logic.
4. DB reads/writes executed.
5. Response returned as render/redirect/download.

### Controller/service split
- Controller: route handlers in `app.py`
- Service-like logic: helper functions in `app.py` + DB functions in `database.py`

### Database tables updated by major operations
- Summary generation: `meetings`, `owners`, `meeting_owners`, `action_items`, `decisions`, `risks`, `blockers`, legacy `summaries`
- Status update: `action_items`
- Slack push logging: `integration_logs`

### Where logic/validation/exceptions are handled
- Logic: `app.py`, `database.py`
- Validation: both layers
- Exceptions: route-level try/except and integration-specific catches

## 10. API Understanding

The application is server-rendered, so APIs are route endpoints primarily invoked by browser forms/navigation.

### Endpoint catalog

| Method | Endpoint | Purpose | Auth | Main Inputs | Main Output |
|---|---|---|---|---|---|
| GET, POST | `/login` | Login or register flow | No | `auth_mode`, credentials, workspace, `next` | Render/redirect + flash |
| GET, POST | `/register` | Legacy alias to register mode | No | n/a | Redirect to `/login?mode=register` |
| GET | `/logout` | End session | Yes | n/a | Redirect to login |
| GET, POST | `/` | Home + generate meeting summary | Yes | `transcript`, `carry_ids[]`, CSRF | Render results + persisted meeting |
| GET | `/history` | Search/filter/paginate meetings | Yes | query filters | Render history page |
| GET | `/meeting/<meeting_id>` | Meeting detail | Yes | path param | Render detail page |
| POST | `/action-item/<item_id>/status` | Update action status | Yes | `status`, `next`, CSRF | Redirect + flash |
| POST | `/meeting/<meeting_id>/push/<platform>` | Push integration payload | Yes | path param, CSRF | Redirect + flash + log |
| GET | `/meeting/<meeting_id>/followup.txt` | Download follow-up text | Yes | path param | `text/plain` attachment |
| GET | `/insights` | Render analytics dashboard | Yes | n/a | Render insights |

### API details notes
- Authentication: session cookie
- CSRF: hidden form field + server validation for POST
- Headers: browser defaults; integration webhook uses `Content-Type: application/json`
- Error responses: primarily redirect/render + flash messages

## 11. Database

### Database used
SQLite

### Table count
11 application tables plus SQLite internal sequence table.

### Tables and purpose
- `workspaces`: tenant boundary
- `users`: identities, password hash, role
- `meetings`: core meeting records
- `owners`: normalized owner names by workspace
- `meeting_owners`: owner responsibilities per meeting
- `action_items`: tasks and execution status
- `decisions`: extracted decisions
- `risks`: extracted risks
- `blockers`: extracted blockers
- `integration_logs`: push audit trail
- `summaries`: legacy summary history

### Keys and relationships
- Primary key: `id` on all tables
- Foreign keys enforce meeting/workspace/user ownership as defined in schema
- Notable relationships:
  - `meetings` -> `workspaces`, `users`
  - `action_items` -> `meetings`, `owners`, optional self-reference (`carried_from_item_id`)
  - `meeting_owners` bridge for many-to-many meeting-owner association

### Indexes
- `idx_meetings_workspace_created`
- `idx_actions_meeting_status`
- `idx_actions_due_date`
- `idx_owners_workspace_name`

### Stored procedures/triggers/views
None.

## 12. Authentication

### Login mechanism
Username/password form post to `/login`.

### Session model
- Session cookie stores `user_id` and CSRF token.
- Session lifetime set via `PERMANENT_SESSION_LIFETIME` (`SESSION_HOURS`).

### JWT/OAuth/refresh tokens
Not used.

### Password storage
Werkzeug password hashing/checking (scrypt-formatted hashes in DB).

### MFA
Not implemented.

### Brute-force controls
In-memory login attempt counters with lockout window (`LOGIN_MAX_ATTEMPTS`, `LOGIN_LOCKOUT_SECONDS`).

## 13. Authorization

### Permission management
- Route-level `login_required`
- Query-level workspace scoping via `_access_where_clause`

### Roles
- `admin`
- `member`

### Admin privileges
Admin without workspace assignment (`workspace_id = NULL`) can access all workspaces.

### Access control behavior
Members are restricted to their workspace records.

## 14. Code Flow (Feature Example)

### Feature: Generate summary from transcript

```text
Button Click (Generate Summary)
-> POST / (Home Form)
-> app.home()
-> build_generation_prompt()
-> Gemini model.generate_content()
-> parse_model_output()
-> generate_followup_message()
-> database.save_meeting_structured()
-> Render updated Home UI (result cards + meeting_id)
```

### File/function path
- Entry UI: `templates/index.html` (`summaryForm`)
- Controller: `app.home`
- Processing helpers: `build_generation_prompt`, `parse_model_output`, `generate_followup_message`
- Persistence: `database.save_meeting_structured`
- End: rendered template response

## 15. Data Flow

### Where data originates
- Primary: user-pasted transcript in web UI
- Secondary: CLI sample transcript file

### Processing
- Prompt assembly
- AI generation
- Structured normalization/fallback parsing

### Storage
- Meeting metadata and structured sections in SQLite tables
- Legacy summary row in `summaries`

### Display
- Home results
- History list
- Detail lifecycle table and sections
- Insights dashboard aggregates

### Deletion
No delete workflow currently implemented in UI/routes.

## 16. Configuration

### What is in `.env`
- AI credentials
- app/session secrets
- default admin/workspace bootstrap values
- integration webhook URLs

### Why API keys are needed
- Gemini key for model inference
- Slack webhook for outbound channel posting

### Config values likely environment-specific
- API keys and webhook URLs
- `SECRET_KEY`
- `MEETING_DB_PATH`
- `SESSION_COOKIE_SECURE`
- login thresholds and session hours

## 17. External Services

### APIs/SDKs
- Google Gemini via `google-generativeai`
- Slack incoming webhook via `urllib.request`

### Why needed
- AI extraction and summarization
- Team communication handoff

### Rate limits/costs
Not encoded in repo; governed by provider account plans.

### Failure handling
- Gemini errors are caught and flashed.
- Slack errors are captured and logged in `integration_logs`.

## 18. File Handling

### Storage locations
- DB stores transcript and structured data
- CLI reads `transcripts/sample_meeting.txt`
- CLI writes `outputs/meeting_summary.txt`

### Upload limits/formats
No web file upload feature yet.

### Compression/encryption/deletion policy
Not implemented for file storage in current repo.

## 19. Logging

### Where logs are stored
- Runtime logs: stdout/stderr via Python logging
- Integration results: `integration_logs` table

### Debugging approach
- Flash messages in UI
- Terminal logs
- Direct DB inspection (`view_db.py`)

### Logging framework
- Standard Python `logging`

## 20. Error Handling

### Exception handling
- AI generation and persistence wrapped in route-level try/except
- Webhook send handles HTTP and general exceptions

### Retry mechanism
No retry queue or automatic retry loop.

### Timeout handling
Webhook send timeout is 10 seconds.

### Offline handling
No offline mode or deferred send queue.

## 21. Performance

### Likely slowest path
`POST /` due external model call latency.

### Caching
No caching layer implemented.

### Pagination
Implemented in history (`page`, `page_size`).

### Lazy loading
Not implemented.

### Background jobs/queues
Not implemented.

### DB optimization
Basic indexes included for common query patterns.

## 22. Security

### Input validation
- Auth form validation
- Status/priority allowlists
- Summary non-empty checks

### SQL injection prevention
Parameterized SQLite queries throughout.

### XSS prevention
Jinja autoescaping on template output by default.

### CSRF
CSRF token generated in session and required for POST forms.

### Encryption
- Passwords hashed (scrypt)
- No field-level encryption for transcript content

### Secrets management
Environment variables via `.env`.

### Security gaps
- No MFA
- No OAuth/SSO
- In-memory lockout may not scale across workers
- Default admin credentials must be rotated in real deployment

## 23. Testing

### Test types present
- Unit tests (database logic)
- Route-level tests via Flask test client
- Integration behavior tests for Slack payload path

### Test execution
```bash
python3 -m unittest discover -s tests -q
```

### Coverage tooling
No explicit coverage report setup.

### E2E tests
Not present.

## 24. Deployment

### Deployment methods in repo
- Gunicorn process (`Procfile`)
- Vercel Python build/routes (`vercel.json`)

### CI/CD
- CI exists on GitHub Actions
- Triggers: push and pull_request to `main`
- Steps: install deps, py_compile, unittest
- CD is not defined in workflow

### Docker/Kubernetes/Jenkins
Not present in repo.

## 25. Git Workflow

### What is known
- CI is configured for `main` branch push/PR.

### What is unknown in this snapshot
`.git` directory is not present in this workspace, so these cannot be verified here:
- production branch naming
- development/release branching model
- commit conventions
- PR policy details

## 26. Monitoring

### Crash monitoring
No Sentry/New Relic-like integration found.

### Analytics
No product analytics integration found.

### Server monitoring and health checks
No explicit health endpoint or monitoring hooks found.

### Practical monitoring currently
- CI status
- runtime logs
- integration logs table

## 27. Code Quality

### Current quality controls
- Route and DB tests exist
- CI compile and test checks

### Linting/formatting/static analysis
No dedicated lint/format/static-analysis tooling configured in repo.

## 28. Common Bugs / Technical Debt

### Common breakpoints
- Model output format drift can degrade parser quality.
- SQLite concurrency/ephemeral-storage constraints in some deployment environments.
- Environment misconfiguration for webhooks/keys causes runtime failures.

### Known issues
- README and scope docs are partially outdated relative to implemented auth and feature set.
- Legacy assets (`static/*`, `templates/base.html`) are likely unused in current UI path.
- `runtime.txt` (3.10) differs from CI Python version (3.12).

## 29. Feature-Level Questions

### Feature: Meeting generation
- Why: convert transcript to actionable output
- How: Gemini prompt + parser + DB persistence
- Files: `app.py`, `database.py`, `templates/index.html`
- API: `POST /`
- Tables: `meetings`, `action_items`, `owners`, `meeting_owners`, `decisions`, `risks`, `blockers`, `summaries`
- Failure: flash error and no meeting result cards

### Feature: Carry-forward unresolved tasks
- Why: continuity across meetings
- How: unresolved tasks checkbox list fed into prompt context
- Files: `templates/index.html`, `app.py`, `database.py`
- API: `POST /`
- Tables: reads from `action_items` and `meetings`
- Failure: generation still works without selected tasks

### Feature: History and filtering
- Why: fast retrieval and reporting of prior meetings
- How: query filters + pagination SQL
- Files: `templates/history.html`, `app.py`, `database.py`
- API: `GET /history`
- Tables: `meetings`, `action_items`, `owners`
- Failure: empty state shown

### Feature: Action item lifecycle update
- Why: track execution state
- How: status form post updates `action_items.status`
- Files: `templates/meeting_detail.html`, `app.py`, `database.py`
- API: `POST /action-item/<id>/status`
- Tables: `action_items`
- Failure: flash “Failed to update status.”

### Feature: Slack integration
- Why: share follow-up in team channel
- How: webhook POST with Slack-compatible text payload
- Files: `templates/meeting_detail.html`, `app.py`, `database.py`
- API: `POST /meeting/<id>/push/slack`
- Tables: `integration_logs`
- Failure: error flash plus failure log item

### Feature: Insights dashboard
- Why: monitor execution quality over time
- How: aggregate SQL queries
- Files: `templates/insights.html`, `app.py`, `database.py`
- API: `GET /insights`
- Tables: `meetings`, `action_items`, `owners`, `blockers`
- Failure: empty states for missing data

## 30. Maintenance

### Update releases
Manual process implied; no automated CD definition found.

### Backup strategy
No built-in automated backup script. Existing repo contains manual backup DB artifact.

### Rollback strategy
Not encoded in repo. Depends on deployment platform practices.

### Database migrations
No Alembic-style migration framework. Uses `CREATE TABLE IF NOT EXISTS` schema initialization.

## 31. Documentation

### Present
- README
- Capstone scope doc
- Additional analysis/review notes

### Missing/partial
- Formal API docs (OpenAPI/Swagger)
- Architecture diagram beyond simple text block
- Dedicated developer onboarding manual
- Explicit database ERD

### Important note
README currently contains stale statements (for example it still claims no authentication).

## 32. If the Project Uses AI

### Model
- Web app default: `gemini-2.5-flash`
- CLI script: `gemini-2.0-flash` (legacy mismatch)

### Why selected
Not explicitly documented; likely speed/cost trade-off typical of flash models.

### Prompt design
Prompt requests strict JSON schema with fields for summary, action items, owners, decisions, risks, blockers and includes carry-forward context.

### Temperature/token settings
Not explicitly configured in code.

### Context management
- Input transcript
- Optional carry-forward unresolved tasks

### Embeddings/vector DB/RAG/fine-tuning
Not implemented.

### Model fallback
No alternate model fallback. Parser fallback exists for malformed output.

## 33. If the Project Uses IoT
Not applicable. No IoT components in this codebase.

## 34. If the Project Uses Mobile Apps
Not applicable. No native or cross-platform mobile app in this codebase.

## 35. Questions for Project Owner or Senior Developer

### Can you explain project in 5 minutes?
Current concise answer:
- It ingests transcript text, uses AI to extract structured follow-up intelligence, stores it with workspace access controls, tracks task status over time, and pushes follow-up to Slack.

### Which feature should I learn first?
- Start with the home generation flow (`POST /`).

### Which files should I read first?
1. `app.py`
2. `database.py`
3. `templates/index.html`
4. `templates/meeting_detail.html`
5. `tests/test_app.py`
6. `tests/test_database.py`

### Which parts are most difficult?
- Robust normalization of model output
- Workspace-aware access filtering and query correctness

### Which parts should I avoid changing casually?
- DB schema and query constraints
- Auth/session/CSRF logic
- Access control clause logic

### What are known issues?
- Documentation drift
- Runtime/CI version mismatch
- SQLite scalability limitations

### What are my responsibilities as contributor?
- Preserve security constraints
- Preserve workspace isolation
- Keep tests passing
- Add tests for behavioral changes

### What is development workflow?
- Local run -> test -> PR to main branch policy (exact branch strategy needs owner confirmation)

### If I have one week, what to learn first?
- Day 1-2: route and template flow
- Day 3: DB schema and query logic
- Day 4: tests
- Day 5: integration/deployment details and cleanup opportunities

## 36. Final Checklist Before Contributing

### Must understand
- Project purpose
- User flow
- Folder structure
- Tech stack
- Architecture
- Frontend flow
- Backend flow
- API flow
- DB schema
- Authentication and authorization
- External integrations
- Run/test/deploy process
- Debug and logging strategy
- Current technical debt and risks

### Current readiness status for this repo snapshot
- Purpose: clear
- User flow: clear
- Structure: clear
- Stack: clear
- Architecture: clear
- Frontend/backend/API flow: clear
- DB/auth/authz: clear
- Integrations: clear
- Build/test/deploy: mostly clear
- Git branch/release governance: not verifiable in this workspace snapshot (missing `.git` metadata)
- Roadmap: partially clear but requires owner validation due stale docs

---

## Appendix A: Key Source Files
- `app.py`
- `database.py`
- `templates/index.html`
- `templates/history.html`
- `templates/meeting_detail.html`
- `templates/insights.html`
- `templates/login.html`
- `tests/test_app.py`
- `tests/test_database.py`
- `.github/workflows/ci.yml`
- `README.md`

## Appendix B: Documentation Drift Notes
- README says no authentication and no user-specific separation, but current code includes login, roles, workspaces, and scoped access controls.
- Scope doc is an early-stage artifact focused on summary history; product has evolved beyond it.
