import json
import logging
import os
import re
import secrets
import sqlite3
import time
from datetime import date, timedelta
from functools import wraps
from typing import Any, Dict, List, Optional, Tuple
from urllib import error as url_error
from urllib import request as url_request
from urllib.parse import urljoin, urlparse

import google.generativeai as genai
from dotenv import load_dotenv
from flask import (
    Flask,
    flash,
    make_response,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from database import (
    ALLOWED_PRIORITIES,
    ALLOWED_STATUSES,
    authenticate_user,
    create_user,
    ensure_default_workspace_and_admin,
    get_dashboard_stats,
    get_meeting_detail,
    get_unresolved_tasks,
    get_user_by_id,
    init_db,
    list_meetings,
    list_owner_names,
    list_workspaces,
    save_integration_log,
    save_meeting_structured,
    update_action_item_status,
)

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()

# Configure Gemini API
genai.configure(api_key=os.getenv("GEMINI_API_KEY"))

# Gemini Model
model = genai.GenerativeModel(os.getenv("GEMINI_MODEL", "gemini-2.5-flash"))

# Flask App
app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "change-this-in-production")
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("SESSION_COOKIE_SECURE", "0") == "1",
    PERMANENT_SESSION_LIFETIME=timedelta(hours=int(os.getenv("SESSION_HOURS", "12"))),
)

init_db()
DEFAULT_WORKSPACE = ensure_default_workspace_and_admin()

INTEGRATION_ENV_MAP = {
    "slack": "SLACK_WEBHOOK_URL",
}

LOGIN_MAX_ATTEMPTS = int(os.getenv("LOGIN_MAX_ATTEMPTS", "5"))
LOGIN_LOCKOUT_SECONDS = int(os.getenv("LOGIN_LOCKOUT_SECONDS", "900"))
_LOGIN_ATTEMPTS: Dict[str, Dict[str, float]] = {}


# ---------------------------------------------------------------------------
# Auth + security helpers
# ---------------------------------------------------------------------------
def _is_safe_redirect(target: str) -> bool:
    if not target:
        return False
    ref_url = urlparse(request.host_url)
    test_url = urlparse(urljoin(request.host_url, target))
    return test_url.scheme in {"http", "https"} and ref_url.netloc == test_url.netloc



def _ensure_csrf_token() -> str:
    token = session.get("csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["csrf_token"] = token
    return token



def _validate_csrf_token() -> bool:
    # Keep tests simple and deterministic.
    if app.config.get("TESTING"):
        return True

    form_token = request.form.get("csrf_token", "")
    session_token = session.get("csrf_token", "")
    if not form_token or not session_token:
        return False
    return secrets.compare_digest(form_token, session_token)



def _client_ip() -> str:
    xff = request.headers.get("X-Forwarded-For", "")
    if xff:
        return xff.split(",", 1)[0].strip()
    return request.remote_addr or "local"



def _attempt_key(username: str) -> str:
    return f"{_client_ip()}:{(username or '').strip().lower()}"



def _remaining_lock_seconds(attempt_key: str) -> int:
    record = _LOGIN_ATTEMPTS.get(attempt_key)
    if not record:
        return 0

    failed_count = int(record.get("count", 0))
    first_failed = float(record.get("first_failed", 0.0))

    if failed_count < LOGIN_MAX_ATTEMPTS:
        return 0

    elapsed = int(time.time() - first_failed)
    remaining = LOGIN_LOCKOUT_SECONDS - elapsed
    if remaining <= 0:
        _LOGIN_ATTEMPTS.pop(attempt_key, None)
        return 0
    return remaining



def _record_failed_login(attempt_key: str) -> None:
    now = time.time()
    record = _LOGIN_ATTEMPTS.get(attempt_key)

    if not record or (now - float(record.get("first_failed", 0.0))) > LOGIN_LOCKOUT_SECONDS:
        _LOGIN_ATTEMPTS[attempt_key] = {"count": 1, "first_failed": now}
        return

    record["count"] = float(record.get("count", 0)) + 1



def _clear_failed_login(attempt_key: str) -> None:
    _LOGIN_ATTEMPTS.pop(attempt_key, None)



def _is_authenticated() -> bool:
    user_id = session.get("user_id")
    if not user_id:
        return False
    return get_user_by_id(user_id) is not None



def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not _is_authenticated():
            flash("Please log in to continue.", "error")
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)

    return wrapped


@app.before_request
def csrf_protect():
    if request.method != "POST":
        return None

    if request.endpoint == "static":
        return None

    if not _validate_csrf_token():
        flash("Security check failed. Please try again.", "error")
        return redirect(request.referrer or url_for("login"))

    return None


# ---------------------------------------------------------------------------
# Existing parsing/helpers
# ---------------------------------------------------------------------------
def _clean_list_item(line: str) -> str:
    """Normalize markdown/numbered list items into plain text."""
    cleaned = re.sub(r"^\s*(?:[-*]|\d+[.)])\s*", "", line)
    cleaned = cleaned.replace("**", "").replace("__", "").strip()
    return cleaned



def parse_meeting_output(raw_text: str):
    """Legacy parser used as fallback when strict JSON parsing fails."""
    if not raw_text:
        return "", [], []

    section = None
    summary_lines = []
    action_items = []
    owners = []

    for raw_line in raw_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        normalized = re.sub(r"[*_`#]", "", line).strip().lower()

        if "meeting summary" in normalized:
            section = "summary"
            continue
        if "action items" in normalized:
            section = "actions"
            continue
        if normalized.startswith("owners") or normalized.endswith("owners") or "owners:" in normalized:
            section = "owners"
            continue

        if normalized in {"---", "***"}:
            continue

        if section == "summary":
            summary_lines.append(line.replace("**", "").strip())
        elif section == "actions":
            cleaned = _clean_list_item(line)
            if cleaned:
                action_items.append(cleaned)
        elif section == "owners":
            cleaned = _clean_list_item(line)
            if cleaned:
                owners.append(cleaned)

    summary = "\n".join(summary_lines).strip()

    if not summary and not action_items and not owners:
        return raw_text.strip(), [], []

    if not summary:
        summary = raw_text.strip()

    return summary, action_items, owners



def _current_user_context() -> Dict[str, Any]:
    user_id = session.get("user_id")
    if user_id:
        user = get_user_by_id(user_id)
        if user:
            return user

    return {
        "id": None,
        "username": "guest",
        "role": "member",
        "workspace_id": DEFAULT_WORKSPACE["id"],
        "workspace_name": DEFAULT_WORKSPACE["name"],
    }


@app.context_processor
def inject_globals():
    return {
        "current_user": _current_user_context(),
        "status_options": ALLOWED_STATUSES,
        "priority_options": ALLOWED_PRIORITIES,
        "integration_platforms": list(INTEGRATION_ENV_MAP.keys()),
        "csrf_token": _ensure_csrf_token(),
        "is_authenticated": _is_authenticated(),
    }



def _extract_json_candidate(raw_text: str) -> Optional[str]:
    if not raw_text:
        return None

    cleaned = raw_text.strip()

    # Remove markdown code fences if present.
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?", "", cleaned, flags=re.IGNORECASE).strip()
        cleaned = re.sub(r"```$", "", cleaned).strip()

    if cleaned.startswith("{") and cleaned.endswith("}"):
        return cleaned

    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        return cleaned[start : end + 1]

    return None



def _normalize_owner_entry(owner_entry: Any) -> Optional[Dict[str, str]]:
    if isinstance(owner_entry, dict):
        name = str(owner_entry.get("name") or "").strip()
        responsibility = str(owner_entry.get("responsibility") or "").strip()
    else:
        text = str(owner_entry or "").strip()
        if not text:
            return None
        if ":" in text:
            name, responsibility = text.split(":", 1)
        elif " - " in text:
            name, responsibility = text.split(" - ", 1)
        else:
            name, responsibility = text, ""
        name = name.strip()
        responsibility = responsibility.strip()

    if not name:
        return None

    return {
        "name": name,
        "responsibility": responsibility,
    }



def _normalize_due_date(value: Any) -> Optional[str]:
    text = str(value or "").strip()
    if not text or text.lower() in {"none", "null", "n/a"}:
        return None

    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        return None



def _normalize_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("Expected a JSON object.")

    summary = str(
        payload.get("summary")
        or payload.get("meeting_summary")
        or payload.get("overview")
        or ""
    ).strip()

    actions_out: List[Dict[str, Any]] = []
    for action in payload.get("action_items", []) or []:
        if isinstance(action, dict):
            task = str(action.get("task") or "").strip()
            owner = str(action.get("owner") or "").strip()
            due_date = _normalize_due_date(action.get("due_date"))
            priority = str(action.get("priority") or "medium").strip().lower()
            status = str(action.get("status") or "Open").strip()
        else:
            task = str(action).strip()
            owner = ""
            due_date = None
            priority = "medium"
            status = "Open"

        if not task:
            continue
        if priority not in ALLOWED_PRIORITIES:
            priority = "medium"
        if status not in ALLOWED_STATUSES:
            status = "Open"

        actions_out.append(
            {
                "task": task,
                "owner": owner,
                "due_date": due_date,
                "priority": priority,
                "status": status,
            }
        )

    owners_index: Dict[str, Dict[str, str]] = {}

    for owner_entry in payload.get("owners", []) or []:
        owner = _normalize_owner_entry(owner_entry)
        if not owner:
            continue
        owners_index[owner["name"].lower()] = owner

    for action in actions_out:
        owner_name = action["owner"].strip()
        if owner_name and owner_name.lower() not in owners_index:
            owners_index[owner_name.lower()] = {
                "name": owner_name,
                "responsibility": "",
            }

    decisions = [
        str(item).strip()
        for item in (payload.get("decisions") or [])
        if str(item).strip()
    ]
    risks = [
        str(item).strip()
        for item in (payload.get("risks") or [])
        if str(item).strip()
    ]
    blockers = [
        str(item).strip()
        for item in (payload.get("blockers") or [])
        if str(item).strip()
    ]

    if not summary:
        raise ValueError("Missing summary in structured output.")

    return {
        "summary": summary,
        "action_items": actions_out,
        "owners": list(owners_index.values()),
        "decisions": decisions,
        "risks": risks,
        "blockers": blockers,
    }



def _legacy_to_structured(raw_text: str) -> Dict[str, Any]:
    summary, action_lines, owner_lines = parse_meeting_output(raw_text)

    action_items = []
    for line in action_lines:
        owner = ""
        owner_match = re.match(r"^([A-Za-z][A-Za-z0-9_.\- ]{1,40})\s+to\s+", line)
        if owner_match:
            owner = owner_match.group(1).strip()

        action_items.append(
            {
                "task": line,
                "owner": owner,
                "due_date": None,
                "priority": "medium",
                "status": "Open",
            }
        )

    owners = []
    for line in owner_lines:
        owner = _normalize_owner_entry(line)
        if owner:
            owners.append(owner)

    return {
        "summary": summary,
        "action_items": action_items,
        "owners": owners,
        "decisions": [],
        "risks": [],
        "blockers": [],
    }



def parse_model_output(raw_output: str) -> Dict[str, Any]:
    candidate = _extract_json_candidate(raw_output)
    if candidate:
        try:
            payload = json.loads(candidate)
            return _normalize_payload(payload)
        except Exception:
            logger.exception("Structured JSON validation failed; using fallback parser.")

    return _legacy_to_structured(raw_output or "")



def build_generation_prompt(transcript: str, carry_forward: List[Dict[str, Any]]) -> str:
    carry_lines = []
    for item in carry_forward:
        carry_lines.append(
            "- Task: {task}; Owner: {owner}; Due: {due}; Status: {status}; Priority: {priority}".format(
                task=item.get("task", ""),
                owner=item.get("owner") or "Unassigned",
                due=item.get("due_date") or "None",
                status=item.get("status") or "Open",
                priority=item.get("priority") or "medium",
            )
        )

    carry_text = "\n".join(carry_lines) if carry_lines else "- None"

    today = date.today().isoformat()

    return f"""
You are a meeting intelligence assistant.

Today's date: {today}

Analyze the transcript and return ONLY valid JSON. Do not include markdown.

Required JSON schema:
{{
  "summary": "2-4 concise sentences",
  "action_items": [
    {{
      "task": "string",
      "owner": "string or empty",
      "due_date": "YYYY-MM-DD or null",
      "priority": "low|medium|high",
      "status": "Open"
    }}
  ],
  "owners": [
    {{
      "name": "string",
      "responsibility": "string"
    }}
  ],
  "decisions": ["string"],
  "risks": ["string"],
  "blockers": ["string"]
}}

Rules:
- action_items must be concrete and actionable.
- Extract due dates when explicit. If not explicit, use null.
- status must be "Open" for all new tasks.
- Add carry-forward context where relevant.
- If a section has no items, return an empty array.

Carry-forward unresolved tasks from previous meetings:
{carry_text}

Transcript:
{transcript}
"""



def generate_followup_message(parsed: Dict[str, Any]) -> str:
    lines = [
        "Subject: Meeting Follow-up",
        "",
        "Summary:",
        parsed.get("summary", ""),
        "",
        "Action Items:",
    ]

    action_items = parsed.get("action_items", []) or []
    if not action_items:
        lines.append("- No action items recorded.")
    else:
        for idx, item in enumerate(action_items, start=1):
            owner = item.get("owner") or "Unassigned"
            due = item.get("due_date") or "No due date"
            priority = (item.get("priority") or "medium").capitalize()
            lines.append(
                f"{idx}. {item.get('task')} (Owner: {owner}; Due: {due}; Priority: {priority}; Status: {item.get('status', 'Open')})"
            )

    if parsed.get("decisions"):
        lines.extend(["", "Decisions:"])
        lines.extend([f"- {d}" for d in parsed["decisions"]])

    if parsed.get("risks"):
        lines.extend(["", "Risks:"])
        lines.extend([f"- {r}" for r in parsed["risks"]])

    if parsed.get("blockers"):
        lines.extend(["", "Blockers:"])
        lines.extend([f"- {b}" for b in parsed["blockers"]])

    lines.extend(["", "Thanks,", "Meeting Summary Agent"])
    return "\n".join(lines)



def build_integration_payload(meeting: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "meeting_id": meeting["id"],
        "workspace": meeting.get("workspace_name"),
        "created_at": meeting.get("created_at"),
        "summary": meeting.get("summary"),
        "action_items": meeting.get("action_items", []),
        "owners": meeting.get("owners", []),
        "decisions": meeting.get("decisions", []),
        "risks": meeting.get("risks", []),
        "blockers": meeting.get("blockers", []),
        "followup_message": meeting.get("followup_message"),
    }


def build_slack_payload(payload: Dict[str, Any]) -> Dict[str, str]:
    """Slack incoming webhooks require at least a `text` field."""
    followup = (payload.get("followup_message") or "").strip()
    if followup:
        return {"text": followup}
    return {"text": generate_followup_message(payload)}


def send_to_integration(platform: str, payload: Dict[str, Any]) -> Tuple[bool, str]:
    env_var = INTEGRATION_ENV_MAP.get(platform)
    if not env_var:
        return False, "Only Slack integration is enabled."

    webhook_url = (os.getenv(env_var) or "").strip().strip("<>").strip()
    if not webhook_url:
        return False, f"{env_var} is not configured in environment variables."

    parsed = urlparse(webhook_url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return False, f"{env_var} must be a valid HTTP(S) webhook URL."

    if parsed.hostname in {"127.0.0.1", "0.0.0.0", "localhost"}:
        return False, (
            f"{env_var} points to a local address ({webhook_url}). "
            "Set it to your Slack Incoming Webhook URL from hooks.slack.com."
        )

    outbound_payload = payload
    if platform == "slack":
        outbound_payload = build_slack_payload(payload)

    data = json.dumps(outbound_payload).encode("utf-8")
    req = url_request.Request(
        webhook_url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with url_request.urlopen(req, timeout=10) as response:
            status = getattr(response, "status", 200)
            body = response.read().decode("utf-8", errors="replace")
            if 200 <= status < 300:
                return True, f"Sent successfully (HTTP {status})."
            return False, f"Integration returned HTTP {status}: {body[:300]}"
    except url_error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        return False, f"HTTPError {exc.code}: {body[:300]}"
    except Exception as exc:  # pragma: no cover - network/runtime dependent
        return False, str(exc)


# ---------------------------------------------------------------------------
# Auth routes
# ---------------------------------------------------------------------------
@app.route("/login", methods=["GET", "POST"])
def login():
    if _is_authenticated():
        return redirect(url_for("home"))

    next_url = request.args.get("next", "")
    if next_url and not _is_safe_redirect(next_url):
        next_url = ""

    mode = request.args.get("mode", "login").strip().lower()
    if mode not in {"login", "register"}:
        mode = "login"

    if request.method == "POST":
        mode = request.form.get("auth_mode", "login").strip().lower()
        if mode not in {"login", "register"}:
            mode = "login"

        if mode == "register":
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            confirm_password = request.form.get("confirm_password", "")
            workspace_name = request.form.get("workspace_name", "Default").strip()

            if not re.fullmatch(r"[A-Za-z0-9_.-]{3,32}", username):
                flash("Username must be 3-32 chars and use letters, numbers, _, ., or -.", "error")
            elif password != confirm_password:
                flash("Password and confirm password do not match.", "error")
            elif len(password) < 8 or not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
                flash("Password must be at least 8 characters and include letters and numbers.", "error")
            else:
                try:
                    create_user(
                        username=username,
                        password=password,
                        workspace_name=workspace_name or "Default",
                        role="member",
                    )
                except ValueError as exc:
                    flash(str(exc), "error")
                except sqlite3.IntegrityError:
                    flash("Username already exists.", "error")
                else:
                    flash("Account created. Please log in.", "success")
                    return redirect(url_for("login", next=next_url))
        else:
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            posted_next = request.form.get("next", "")

            attempt_key = _attempt_key(username)
            lock_seconds = _remaining_lock_seconds(attempt_key)
            if lock_seconds > 0:
                flash(f"Too many failed attempts. Try again in {lock_seconds} seconds.", "error")
                return render_template(
                    "login.html",
                    next_url=next_url,
                    auth_mode=mode,
                    workspaces=list_workspaces(),
                )

            user = authenticate_user(username, password)
            if user:
                _clear_failed_login(attempt_key)

                session.clear()
                session["user_id"] = user["id"]
                session.permanent = True
                _ensure_csrf_token()

                redirect_target = posted_next or next_url or url_for("home")
                if not _is_safe_redirect(redirect_target):
                    redirect_target = url_for("home")

                flash("Logged in successfully.", "success")
                return redirect(redirect_target)

            _record_failed_login(attempt_key)
            lock_seconds = _remaining_lock_seconds(attempt_key)
            if lock_seconds > 0:
                flash(f"Too many failed attempts. Try again in {lock_seconds} seconds.", "error")
            else:
                flash("Invalid username or password.", "error")

    return render_template(
        "login.html",
        next_url=next_url,
        auth_mode=mode,
        workspaces=list_workspaces(),
    )


@app.route("/register", methods=["GET", "POST"])
def register():
    flash("Create account is available on login page.", "success")
    return redirect(url_for("login", mode="register"))


@app.route("/logout")
def logout():
    session.clear()
    flash("Logged out.", "success")
    return redirect(url_for("login"))


# ---------------------------------------------------------------------------
# Main app routes
# ---------------------------------------------------------------------------
@app.route("/", methods=["GET", "POST"])
@login_required
def home():
    user = _current_user_context()
    transcript = ""
    result: Dict[str, Any] = {}
    unresolved_tasks = get_unresolved_tasks(user, limit=10)

    if request.method == "POST":
        transcript = request.form.get("transcript", "").strip()
        carry_ids = {
            int(item_id)
            for item_id in request.form.getlist("carry_ids")
            if item_id.isdigit()
        }
        carry_forward = [task for task in unresolved_tasks if task["id"] in carry_ids]

        if not transcript:
            flash("Please provide a transcript.", "error")
        else:
            prompt = build_generation_prompt(transcript, carry_forward)

            try:
                response = model.generate_content(prompt)
                raw_output = response.text if getattr(response, "text", None) else str(response)
                parsed = parse_model_output(raw_output)
                followup_message = generate_followup_message(parsed)

                meeting_id = save_meeting_structured(
                    transcript=transcript,
                    parsed=parsed,
                    user_context=user,
                    title=request.form.get("title", "").strip() or None,
                    followup_message=followup_message,
                )

                result = {
                    **parsed,
                    "meeting_id": meeting_id,
                    "followup_message": followup_message,
                }

                unresolved_tasks = get_unresolved_tasks(user, limit=10)
                flash("Meeting summary generated and saved.", "success")
            except Exception as exc:
                logger.exception("Failed to generate or save meeting summary.")
                flash(f"Error while generating summary: {exc}", "error")

    return render_template(
        "index.html",
        transcript=transcript,
        result=result,
        unresolved_tasks=unresolved_tasks,
    )


@app.route("/history")
@login_required
def history():
    user = _current_user_context()
    filters = {
        "q": request.args.get("q", ""),
        "owner": request.args.get("owner", ""),
        "status": request.args.get("status", ""),
        "start_date": request.args.get("start_date", ""),
        "end_date": request.args.get("end_date", ""),
        "sort": request.args.get("sort", "newest"),
        "page": request.args.get("page", "1"),
        "page_size": request.args.get("page_size", "8"),
    }

    history_data = list_meetings(user_context=user, filters=filters)

    return render_template(
        "history.html",
        meetings=history_data["meetings"],
        pagination=history_data,
        filters=filters,
        owner_options=list_owner_names(user),
    )


@app.route("/meeting/<int:meeting_id>")
@login_required
def meeting_detail(meeting_id: int):
    user = _current_user_context()
    meeting = get_meeting_detail(meeting_id, user)
    if not meeting:
        flash("Meeting not found or not accessible.", "error")
        return redirect(url_for("history"))

    return render_template(
        "meeting_detail.html",
        meeting=meeting,
        today=date.today().isoformat(),
    )


@app.route("/action-item/<int:item_id>/status", methods=["POST"])
@login_required
def update_action_status(item_id: int):
    user = _current_user_context()
    next_url = request.form.get("next") or url_for("history")
    new_status = request.form.get("status", "")

    if update_action_item_status(item_id, new_status, user):
        flash("Action item status updated.", "success")
    else:
        flash("Failed to update status.", "error")

    return redirect(next_url)


@app.route("/meeting/<int:meeting_id>/push/<platform>", methods=["POST"])
@login_required
def push_integration(meeting_id: int, platform: str):
    user = _current_user_context()
    meeting = get_meeting_detail(meeting_id, user)

    if not meeting:
        flash("Meeting not found.", "error")
        return redirect(url_for("history"))

    platform = platform.lower()
    payload = build_integration_payload(meeting)
    success, message = send_to_integration(platform, payload)

    save_integration_log(
        meeting_id=meeting_id,
        platform=platform,
        success=success,
        response_text=message,
    )

    flash(
        f"{platform.title()} integration: {message}",
        "success" if success else "error",
    )
    return redirect(url_for("meeting_detail", meeting_id=meeting_id))


@app.route("/meeting/<int:meeting_id>/followup.txt")
@login_required
def download_followup(meeting_id: int):
    user = _current_user_context()
    meeting = get_meeting_detail(meeting_id, user)

    if not meeting:
        flash("Meeting not found.", "error")
        return redirect(url_for("history"))

    followup = meeting.get("followup_message") or generate_followup_message(meeting)

    response = make_response(followup)
    response.headers["Content-Type"] = "text/plain; charset=utf-8"
    response.headers["Content-Disposition"] = f"attachment; filename=meeting-{meeting_id}-followup.txt"
    return response


@app.route("/insights")
@login_required
def insights():
    user = _current_user_context()
    stats = get_dashboard_stats(user)
    return render_template("insights.html", stats=stats)


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000)),
        debug=True,
    )
