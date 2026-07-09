import os
import sqlite3
from typing import Any, Dict, List, Optional, Tuple

from werkzeug.security import check_password_hash, generate_password_hash

DB_PATH = os.getenv("MEETING_DB_PATH", "meeting_summaries.db")

ALLOWED_STATUSES = ("Open", "In Progress", "Done", "Blocked")
ALLOWED_PRIORITIES = ("low", "medium", "high")


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _rows_to_dicts(rows: List[sqlite3.Row]) -> List[Dict[str, Any]]:
    return [dict(row) for row in rows]


def init_db() -> None:
    with get_connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS summaries(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                summary TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS workspaces(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS users(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'member' CHECK(role IN ('admin', 'member')),
                workspace_id INTEGER,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(workspace_id) REFERENCES workspaces(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS meetings(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                workspace_id INTEGER NOT NULL,
                created_by INTEGER,
                title TEXT,
                transcript TEXT,
                summary TEXT NOT NULL,
                followup_message TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE,
                FOREIGN KEY(created_by) REFERENCES users(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS owners(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                workspace_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(workspace_id, name),
                FOREIGN KEY(workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS meeting_owners(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                meeting_id INTEGER NOT NULL,
                owner_id INTEGER NOT NULL,
                responsibility TEXT,
                UNIQUE(meeting_id, owner_id),
                FOREIGN KEY(meeting_id) REFERENCES meetings(id) ON DELETE CASCADE,
                FOREIGN KEY(owner_id) REFERENCES owners(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS action_items(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                meeting_id INTEGER NOT NULL,
                task TEXT NOT NULL,
                owner_id INTEGER,
                due_date TEXT,
                priority TEXT NOT NULL DEFAULT 'medium' CHECK(priority IN ('low', 'medium', 'high')),
                status TEXT NOT NULL DEFAULT 'Open' CHECK(status IN ('Open', 'In Progress', 'Done', 'Blocked')),
                carried_from_item_id INTEGER,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(meeting_id) REFERENCES meetings(id) ON DELETE CASCADE,
                FOREIGN KEY(owner_id) REFERENCES owners(id) ON DELETE SET NULL,
                FOREIGN KEY(carried_from_item_id) REFERENCES action_items(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS decisions(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                meeting_id INTEGER NOT NULL,
                decision TEXT NOT NULL,
                FOREIGN KEY(meeting_id) REFERENCES meetings(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS risks(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                meeting_id INTEGER NOT NULL,
                risk TEXT NOT NULL,
                FOREIGN KEY(meeting_id) REFERENCES meetings(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS blockers(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                meeting_id INTEGER NOT NULL,
                blocker TEXT NOT NULL,
                FOREIGN KEY(meeting_id) REFERENCES meetings(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS integration_logs(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                meeting_id INTEGER NOT NULL,
                platform TEXT NOT NULL,
                success INTEGER NOT NULL,
                response_text TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(meeting_id) REFERENCES meetings(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_meetings_workspace_created ON meetings(workspace_id, created_at DESC);
            CREATE INDEX IF NOT EXISTS idx_actions_meeting_status ON action_items(meeting_id, status);
            CREATE INDEX IF NOT EXISTS idx_actions_due_date ON action_items(due_date);
            CREATE INDEX IF NOT EXISTS idx_owners_workspace_name ON owners(workspace_id, name);
            """
        )



def get_or_create_workspace(name: str) -> Dict[str, Any]:
    clean_name = (name or "Default").strip() or "Default"
    with get_connection() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO workspaces(name) VALUES(?)",
            (clean_name,),
        )
        row = conn.execute(
            "SELECT id, name, created_at FROM workspaces WHERE name = ?",
            (clean_name,),
        ).fetchone()
    return dict(row)



def list_workspaces() -> List[Dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT id, name FROM workspaces ORDER BY name ASC"
        ).fetchall()
    return _rows_to_dicts(rows)



def ensure_default_workspace_and_admin() -> Dict[str, Any]:
    default_workspace_name = os.getenv("DEFAULT_WORKSPACE_NAME", "Default")
    admin_username = os.getenv("DEFAULT_ADMIN_USERNAME", "admin")
    admin_password = os.getenv("DEFAULT_ADMIN_PASSWORD", "admin123")

    workspace = get_or_create_workspace(default_workspace_name)

    with get_connection() as conn:
        existing = conn.execute(
            "SELECT id FROM users WHERE username = ?",
            (admin_username,),
        ).fetchone()

        if not existing:
            conn.execute(
                """
                INSERT INTO users(username, password_hash, role, workspace_id)
                VALUES(?, ?, 'admin', NULL)
                """,
                (
                    admin_username,
                    generate_password_hash(admin_password),
                ),
            )

    return workspace



def create_user(
    username: str,
    password: str,
    workspace_name: str,
    role: str = "member",
) -> Dict[str, Any]:
    clean_username = (username or "").strip()
    if not clean_username:
        raise ValueError("Username is required.")
    if not password or len(password) < 6:
        raise ValueError("Password must be at least 6 characters.")

    clean_role = "admin" if role == "admin" else "member"
    workspace = get_or_create_workspace(workspace_name or "Default")

    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO users(username, password_hash, role, workspace_id)
            VALUES(?, ?, ?, ?)
            """,
            (
                clean_username,
                generate_password_hash(password),
                clean_role,
                workspace["id"],
            ),
        )
        user_id = conn.execute("SELECT last_insert_rowid() as id").fetchone()["id"]

    return get_user_by_id(user_id)



def get_user_by_id(user_id: Optional[int]) -> Optional[Dict[str, Any]]:
    if not user_id:
        return None

    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT
                u.id,
                u.username,
                u.role,
                u.workspace_id,
                w.name AS workspace_name,
                u.created_at
            FROM users u
            LEFT JOIN workspaces w ON w.id = u.workspace_id
            WHERE u.id = ?
            """,
            (user_id,),
        ).fetchone()

    return dict(row) if row else None



def authenticate_user(username: str, password: str) -> Optional[Dict[str, Any]]:
    clean_username = (username or "").strip()
    if not clean_username or not password:
        return None

    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT
                u.id,
                u.username,
                u.password_hash,
                u.role,
                u.workspace_id,
                w.name AS workspace_name
            FROM users u
            LEFT JOIN workspaces w ON w.id = u.workspace_id
            WHERE u.username = ?
            """,
            (clean_username,),
        ).fetchone()

    if not row or not check_password_hash(row["password_hash"], password):
        return None

    user = dict(row)
    user.pop("password_hash", None)
    return user



def _access_where_clause(user_context: Dict[str, Any], alias: str = "m") -> Tuple[str, List[Any]]:
    if user_context.get("role") == "admin" and not user_context.get("workspace_id"):
        return "1=1", []

    workspace_id = user_context.get("workspace_id")
    if workspace_id:
        return f"{alias}.workspace_id = ?", [workspace_id]

    # Final safety fallback (guest with no workspace set): nothing visible.
    return "1=0", []



def _upsert_owner(conn: sqlite3.Connection, workspace_id: int, owner_name: str) -> Optional[int]:
    name = (owner_name or "").strip()
    if not name:
        return None

    conn.execute(
        "INSERT OR IGNORE INTO owners(workspace_id, name) VALUES(?, ?)",
        (workspace_id, name),
    )
    row = conn.execute(
        "SELECT id FROM owners WHERE workspace_id = ? AND name = ?",
        (workspace_id, name),
    ).fetchone()
    return row["id"] if row else None



def save_meeting_structured(
    transcript: str,
    parsed: Dict[str, Any],
    user_context: Dict[str, Any],
    title: Optional[str] = None,
    followup_message: str = "",
) -> int:
    workspace_id = user_context.get("workspace_id")
    if not workspace_id:
        workspace_id = get_or_create_workspace("Default")["id"]

    creator_id = user_context.get("id")
    summary = (parsed.get("summary") or "").strip()
    if not summary:
        raise ValueError("Summary cannot be empty.")

    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO meetings(workspace_id, created_by, title, transcript, summary, followup_message)
            VALUES(?, ?, ?, ?, ?, ?)
            """,
            (workspace_id, creator_id, title, transcript, summary, followup_message),
        )
        meeting_id = conn.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]

        owner_ids_by_name: Dict[str, int] = {}
        for owner in parsed.get("owners", []):
            if isinstance(owner, dict):
                owner_name = (owner.get("name") or "").strip()
                responsibility = (owner.get("responsibility") or "").strip()
            else:
                owner_name = str(owner).strip()
                responsibility = ""

            owner_id = _upsert_owner(conn, workspace_id, owner_name)
            if not owner_id:
                continue

            owner_ids_by_name[owner_name.lower()] = owner_id
            conn.execute(
                """
                INSERT INTO meeting_owners(meeting_id, owner_id, responsibility)
                VALUES(?, ?, ?)
                ON CONFLICT(meeting_id, owner_id)
                DO UPDATE SET responsibility = excluded.responsibility
                """,
                (meeting_id, owner_id, responsibility),
            )

        for action in parsed.get("action_items", []):
            if isinstance(action, dict):
                task = (action.get("task") or "").strip()
                owner_name = (action.get("owner") or "").strip()
                due_date = (action.get("due_date") or "").strip() or None
                priority = (action.get("priority") or "medium").strip().lower()
                status = (action.get("status") or "Open").strip()
                carried_from_item_id = action.get("carried_from_item_id")
            else:
                task = str(action).strip()
                owner_name = ""
                due_date = None
                priority = "medium"
                status = "Open"
                carried_from_item_id = None

            if not task:
                continue

            if priority not in ALLOWED_PRIORITIES:
                priority = "medium"
            if status not in ALLOWED_STATUSES:
                status = "Open"

            owner_id = None
            if owner_name:
                owner_id = owner_ids_by_name.get(owner_name.lower())
                if not owner_id:
                    owner_id = _upsert_owner(conn, workspace_id, owner_name)
                    if owner_id:
                        owner_ids_by_name[owner_name.lower()] = owner_id

            conn.execute(
                """
                INSERT INTO action_items(
                    meeting_id, task, owner_id, due_date, priority, status, carried_from_item_id
                ) VALUES(?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    meeting_id,
                    task,
                    owner_id,
                    due_date,
                    priority,
                    status,
                    carried_from_item_id,
                ),
            )

        for decision in parsed.get("decisions", []):
            text = str(decision).strip()
            if text:
                conn.execute(
                    "INSERT INTO decisions(meeting_id, decision) VALUES(?, ?)",
                    (meeting_id, text),
                )

        for risk in parsed.get("risks", []):
            text = str(risk).strip()
            if text:
                conn.execute(
                    "INSERT INTO risks(meeting_id, risk) VALUES(?, ?)",
                    (meeting_id, text),
                )

        for blocker in parsed.get("blockers", []):
            text = str(blocker).strip()
            if text:
                conn.execute(
                    "INSERT INTO blockers(meeting_id, blocker) VALUES(?, ?)",
                    (meeting_id, text),
                )

        # Backward compatibility: continue writing plain summary history too.
        conn.execute("INSERT INTO summaries(summary) VALUES(?)", (summary,))

    return meeting_id



def list_owner_names(user_context: Dict[str, Any]) -> List[str]:
    access_clause, access_params = _access_where_clause(user_context, alias="m")

    query = f"""
        SELECT DISTINCT o.name
        FROM owners o
        JOIN action_items ai ON ai.owner_id = o.id
        JOIN meetings m ON m.id = ai.meeting_id
        WHERE {access_clause}
        ORDER BY o.name ASC
    """

    with get_connection() as conn:
        rows = conn.execute(query, tuple(access_params)).fetchall()

    return [row["name"] for row in rows]



def list_meetings(
    user_context: Dict[str, Any],
    filters: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    filters = filters or {}

    query_text = (filters.get("q") or "").strip().lower()
    owner = (filters.get("owner") or "").strip().lower()
    status = (filters.get("status") or "").strip()
    start_date = (filters.get("start_date") or "").strip()
    end_date = (filters.get("end_date") or "").strip()
    sort = (filters.get("sort") or "newest").strip()

    try:
        page = max(1, int(filters.get("page", 1)))
    except (TypeError, ValueError):
        page = 1

    try:
        page_size = max(1, min(50, int(filters.get("page_size", 8))))
    except (TypeError, ValueError):
        page_size = 8

    where_parts = []
    params: List[Any] = []

    access_clause, access_params = _access_where_clause(user_context, alias="m")
    where_parts.append(access_clause)
    params.extend(access_params)

    if query_text:
        like = f"%{query_text}%"
        where_parts.append(
            """
            (
                LOWER(m.summary) LIKE ?
                OR LOWER(COALESCE(m.transcript, '')) LIKE ?
                OR EXISTS(
                    SELECT 1 FROM action_items ai
                    WHERE ai.meeting_id = m.id AND LOWER(ai.task) LIKE ?
                )
            )
            """
        )
        params.extend([like, like, like])

    if owner:
        where_parts.append(
            """
            EXISTS(
                SELECT 1
                FROM action_items ai
                LEFT JOIN owners o ON o.id = ai.owner_id
                WHERE ai.meeting_id = m.id
                AND LOWER(COALESCE(o.name, '')) = ?
            )
            """
        )
        params.append(owner)

    if status and status in ALLOWED_STATUSES:
        where_parts.append(
            """
            EXISTS(
                SELECT 1 FROM action_items ai
                WHERE ai.meeting_id = m.id AND ai.status = ?
            )
            """
        )
        params.append(status)

    if start_date:
        where_parts.append("DATE(m.created_at) >= DATE(?)")
        params.append(start_date)

    if end_date:
        where_parts.append("DATE(m.created_at) <= DATE(?)")
        params.append(end_date)

    where_sql = " AND ".join(where_parts)
    order_sql = "m.created_at DESC, m.id DESC" if sort != "oldest" else "m.created_at ASC, m.id ASC"

    count_query = f"SELECT COUNT(*) AS total FROM meetings m WHERE {where_sql}"
    data_query = f"""
        SELECT
            m.id,
            m.summary,
            m.created_at,
            m.title,
            w.name AS workspace_name,
            COALESCE((SELECT COUNT(*) FROM action_items ai WHERE ai.meeting_id = m.id), 0) AS task_count,
            COALESCE((SELECT COUNT(*) FROM action_items ai WHERE ai.meeting_id = m.id AND ai.status != 'Done'), 0) AS open_task_count,
            COALESCE((SELECT COUNT(*) FROM action_items ai WHERE ai.meeting_id = m.id
                      AND ai.due_date IS NOT NULL
                      AND DATE(ai.due_date) < DATE('now')
                      AND ai.status != 'Done'), 0) AS overdue_task_count,
            COALESCE((
                SELECT GROUP_CONCAT(DISTINCT o.name)
                FROM action_items ai
                LEFT JOIN owners o ON o.id = ai.owner_id
                WHERE ai.meeting_id = m.id AND o.name IS NOT NULL
            ), '') AS owner_names
        FROM meetings m
        JOIN workspaces w ON w.id = m.workspace_id
        WHERE {where_sql}
        ORDER BY {order_sql}
        LIMIT ? OFFSET ?
    """

    offset = (page - 1) * page_size

    with get_connection() as conn:
        total = conn.execute(count_query, tuple(params)).fetchone()["total"]
        rows = conn.execute(data_query, tuple(params + [page_size, offset])).fetchall()

    meetings = _rows_to_dicts(rows)
    for meeting in meetings:
        summary = meeting["summary"] or ""
        meeting["summary_preview"] = summary if len(summary) <= 220 else summary[:220].rstrip() + "..."
        meeting["owner_list"] = [name.strip() for name in (meeting.get("owner_names") or "").split(",") if name.strip()]

    total_pages = max(1, (total + page_size - 1) // page_size)

    return {
        "meetings": meetings,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
    }



def get_meeting_detail(meeting_id: int, user_context: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    access_clause, access_params = _access_where_clause(user_context, alias="m")

    with get_connection() as conn:
        meeting_row = conn.execute(
            f"""
            SELECT
                m.id,
                m.workspace_id,
                m.created_by,
                m.title,
                m.transcript,
                m.summary,
                m.followup_message,
                m.created_at,
                w.name AS workspace_name,
                u.username AS created_by_username
            FROM meetings m
            JOIN workspaces w ON w.id = m.workspace_id
            LEFT JOIN users u ON u.id = m.created_by
            WHERE m.id = ? AND {access_clause}
            """,
            tuple([meeting_id] + access_params),
        ).fetchone()

        if not meeting_row:
            return None

        actions = conn.execute(
            """
            SELECT
                ai.id,
                ai.task,
                ai.due_date,
                ai.priority,
                ai.status,
                ai.carried_from_item_id,
                COALESCE(o.name, '') AS owner
            FROM action_items ai
            LEFT JOIN owners o ON o.id = ai.owner_id
            WHERE ai.meeting_id = ?
            ORDER BY ai.id ASC
            """,
            (meeting_id,),
        ).fetchall()

        meeting_owners = conn.execute(
            """
            SELECT
                o.name,
                COALESCE(mo.responsibility, '') AS responsibility
            FROM meeting_owners mo
            JOIN owners o ON o.id = mo.owner_id
            WHERE mo.meeting_id = ?
            ORDER BY o.name ASC
            """,
            (meeting_id,),
        ).fetchall()

        decisions = conn.execute(
            "SELECT decision FROM decisions WHERE meeting_id = ? ORDER BY id ASC",
            (meeting_id,),
        ).fetchall()

        risks = conn.execute(
            "SELECT risk FROM risks WHERE meeting_id = ? ORDER BY id ASC",
            (meeting_id,),
        ).fetchall()

        blockers = conn.execute(
            "SELECT blocker FROM blockers WHERE meeting_id = ? ORDER BY id ASC",
            (meeting_id,),
        ).fetchall()

        logs = conn.execute(
            """
            SELECT platform, success, response_text, created_at
            FROM integration_logs
            WHERE meeting_id = ?
              AND platform = 'slack'
            ORDER BY id DESC
            """,
            (meeting_id,),
        ).fetchall()

    meeting = dict(meeting_row)
    meeting["action_items"] = _rows_to_dicts(actions)
    meeting["owners"] = _rows_to_dicts(meeting_owners)
    meeting["decisions"] = [row["decision"] for row in decisions]
    meeting["risks"] = [row["risk"] for row in risks]
    meeting["blockers"] = [row["blocker"] for row in blockers]
    meeting["integration_logs"] = _rows_to_dicts(logs)

    return meeting



def update_action_item_status(item_id: int, new_status: str, user_context: Dict[str, Any]) -> bool:
    if new_status not in ALLOWED_STATUSES:
        return False

    access_clause, access_params = _access_where_clause(user_context, alias="m")

    with get_connection() as conn:
        row = conn.execute(
            f"""
            SELECT ai.id
            FROM action_items ai
            JOIN meetings m ON m.id = ai.meeting_id
            WHERE ai.id = ? AND {access_clause}
            """,
            tuple([item_id] + access_params),
        ).fetchone()

        if not row:
            return False

        conn.execute(
            "UPDATE action_items SET status = ? WHERE id = ?",
            (new_status, item_id),
        )

    return True



def get_unresolved_tasks(user_context: Dict[str, Any], limit: int = 8) -> List[Dict[str, Any]]:
    access_clause, access_params = _access_where_clause(user_context, alias="m")

    with get_connection() as conn:
        rows = conn.execute(
            f"""
            SELECT
                ai.id,
                ai.task,
                ai.status,
                ai.priority,
                ai.due_date,
                m.id AS meeting_id,
                m.created_at AS meeting_created_at,
                COALESCE(o.name, '') AS owner
            FROM action_items ai
            JOIN meetings m ON m.id = ai.meeting_id
            LEFT JOIN owners o ON o.id = ai.owner_id
            WHERE {access_clause}
              AND ai.status IN ('Open', 'In Progress', 'Blocked')
            ORDER BY
                CASE WHEN ai.due_date IS NULL THEN 1 ELSE 0 END,
                ai.due_date ASC,
                ai.id DESC
            LIMIT ?
            """,
            tuple(access_params + [max(1, min(limit, 50))]),
        ).fetchall()

    return _rows_to_dicts(rows)



def get_dashboard_stats(user_context: Dict[str, Any]) -> Dict[str, Any]:
    access_clause, access_params = _access_where_clause(user_context, alias="m")

    with get_connection() as conn:
        total_meetings = conn.execute(
            f"SELECT COUNT(*) AS total FROM meetings m WHERE {access_clause}",
            tuple(access_params),
        ).fetchone()["total"]

        total_tasks = conn.execute(
            f"""
            SELECT COUNT(*) AS total
            FROM action_items ai
            JOIN meetings m ON m.id = ai.meeting_id
            WHERE {access_clause}
            """,
            tuple(access_params),
        ).fetchone()["total"]

        done_tasks = conn.execute(
            f"""
            SELECT COUNT(*) AS total
            FROM action_items ai
            JOIN meetings m ON m.id = ai.meeting_id
            WHERE {access_clause} AND ai.status = 'Done'
            """,
            tuple(access_params),
        ).fetchone()["total"]

        overdue_tasks = conn.execute(
            f"""
            SELECT COUNT(*) AS total
            FROM action_items ai
            JOIN meetings m ON m.id = ai.meeting_id
            WHERE {access_clause}
              AND ai.due_date IS NOT NULL
              AND DATE(ai.due_date) < DATE('now')
              AND ai.status != 'Done'
            """,
            tuple(access_params),
        ).fetchone()["total"]

        owner_workload = conn.execute(
            f"""
            SELECT
                COALESCE(o.name, 'Unassigned') AS owner,
                COUNT(*) AS open_count
            FROM action_items ai
            JOIN meetings m ON m.id = ai.meeting_id
            LEFT JOIN owners o ON o.id = ai.owner_id
            WHERE {access_clause}
              AND ai.status != 'Done'
            GROUP BY COALESCE(o.name, 'Unassigned')
            ORDER BY open_count DESC, owner ASC
            LIMIT 10
            """,
            tuple(access_params),
        ).fetchall()

        recurring_blockers = conn.execute(
            f"""
            SELECT
                b.blocker,
                COUNT(*) AS mention_count
            FROM blockers b
            JOIN meetings m ON m.id = b.meeting_id
            WHERE {access_clause}
            GROUP BY b.blocker
            HAVING COUNT(*) > 1
            ORDER BY mention_count DESC, b.blocker ASC
            LIMIT 10
            """,
            tuple(access_params),
        ).fetchall()

        status_breakdown = conn.execute(
            f"""
            SELECT
                ai.status,
                COUNT(*) AS count
            FROM action_items ai
            JOIN meetings m ON m.id = ai.meeting_id
            WHERE {access_clause}
            GROUP BY ai.status
            ORDER BY count DESC
            """,
            tuple(access_params),
        ).fetchall()

    completion_rate = round((done_tasks / total_tasks) * 100, 1) if total_tasks else 0.0

    return {
        "total_meetings": total_meetings,
        "total_tasks": total_tasks,
        "done_tasks": done_tasks,
        "overdue_tasks": overdue_tasks,
        "completion_rate": completion_rate,
        "owner_workload": _rows_to_dicts(owner_workload),
        "recurring_blockers": _rows_to_dicts(recurring_blockers),
        "status_breakdown": _rows_to_dicts(status_breakdown),
    }



def save_integration_log(
    meeting_id: int,
    platform: str,
    success: bool,
    response_text: str,
) -> None:
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO integration_logs(meeting_id, platform, success, response_text)
            VALUES(?, ?, ?, ?)
            """,
            (meeting_id, platform, 1 if success else 0, (response_text or "")[:2000]),
        )


# ---------------------------------------------------------------------------
# Backward-compatible helpers (used by existing CLI/tests and legacy docs)
# ---------------------------------------------------------------------------

def save_to_db(summary: str) -> None:
    init_db()
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO summaries(summary) VALUES(?)",
            (summary,),
        )



def get_all_summaries() -> List[Tuple[int, str]]:
    init_db()
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT id, summary FROM summaries ORDER BY id DESC"
        ).fetchall()
    return [(row["id"], row["summary"]) for row in rows]
