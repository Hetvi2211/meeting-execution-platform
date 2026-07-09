import os
import tempfile
import unittest

import database


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.original_db_path = database.DB_PATH
        database.DB_PATH = os.path.join(self.tmpdir.name, "db_test.db")

        database.init_db()
        self.default_workspace = database.ensure_default_workspace_and_admin()

        self.user_context = {
            "id": None,
            "username": "guest",
            "role": "member",
            "workspace_id": self.default_workspace["id"],
            "workspace_name": self.default_workspace["name"],
        }

    def tearDown(self):
        database.DB_PATH = self.original_db_path
        self.tmpdir.cleanup()

    def test_create_and_authenticate_user(self):
        created = database.create_user(
            username="rahul",
            password="secret123",
            workspace_name="Marketing",
            role="member",
        )

        self.assertEqual(created["username"], "rahul")
        self.assertEqual(created["role"], "member")

        auth_user = database.authenticate_user("rahul", "secret123")
        self.assertIsNotNone(auth_user)
        self.assertEqual(auth_user["username"], "rahul")
        self.assertEqual(auth_user["workspace_name"], "Marketing")

    def test_save_structured_meeting_and_query_filters(self):
        parsed = {
            "summary": "Q3 launch discussion",
            "action_items": [
                {
                    "task": "Prepare landing page",
                    "owner": "Rahul",
                    "due_date": "2026-07-15",
                    "priority": "high",
                    "status": "Open",
                },
                {
                    "task": "Finalize onboarding copy",
                    "owner": "Meera",
                    "due_date": None,
                    "priority": "medium",
                    "status": "Open",
                },
            ],
            "owners": [
                {"name": "Rahul", "responsibility": "Marketing assets"},
                {"name": "Meera", "responsibility": "Copy"},
            ],
            "decisions": ["Launch on Aug 15"],
            "risks": ["Notification delay"],
            "blockers": ["QA environment issues"],
        }

        meeting_id = database.save_meeting_structured(
            transcript="meeting transcript",
            parsed=parsed,
            user_context=self.user_context,
            followup_message="followup",
        )

        detail = database.get_meeting_detail(meeting_id, self.user_context)
        self.assertEqual(detail["summary"], "Q3 launch discussion")
        self.assertEqual(len(detail["action_items"]), 2)
        self.assertEqual(detail["decisions"][0], "Launch on Aug 15")

        owner_filtered = database.list_meetings(
            self.user_context,
            {"owner": "Rahul", "page": 1, "page_size": 10},
        )
        self.assertEqual(owner_filtered["total"], 1)

        status_filtered = database.list_meetings(
            self.user_context,
            {"status": "Open", "page": 1, "page_size": 10},
        )
        self.assertEqual(status_filtered["total"], 1)

    def test_unresolved_and_dashboard_stats(self):
        parsed_1 = {
            "summary": "Meeting one",
            "action_items": [
                {
                    "task": "Open overdue task",
                    "owner": "A",
                    "due_date": "2000-01-01",
                    "priority": "high",
                    "status": "Open",
                },
                {
                    "task": "Done task",
                    "owner": "B",
                    "due_date": "2030-01-01",
                    "priority": "low",
                    "status": "Done",
                },
            ],
            "owners": [
                {"name": "A", "responsibility": "Task A"},
                {"name": "B", "responsibility": "Task B"},
            ],
            "decisions": [],
            "risks": [],
            "blockers": ["Dependency blocked"],
        }

        parsed_2 = {
            "summary": "Meeting two",
            "action_items": [
                {
                    "task": "Another open task",
                    "owner": "A",
                    "due_date": None,
                    "priority": "medium",
                    "status": "In Progress",
                }
            ],
            "owners": [{"name": "A", "responsibility": "Task owner"}],
            "decisions": [],
            "risks": [],
            "blockers": ["Dependency blocked"],
        }

        database.save_meeting_structured("t1", parsed_1, self.user_context, followup_message="f1")
        database.save_meeting_structured("t2", parsed_2, self.user_context, followup_message="f2")

        unresolved = database.get_unresolved_tasks(self.user_context, limit=10)
        self.assertEqual(len(unresolved), 2)

        stats = database.get_dashboard_stats(self.user_context)
        self.assertEqual(stats["total_meetings"], 2)
        self.assertEqual(stats["total_tasks"], 3)
        self.assertEqual(stats["done_tasks"], 1)
        self.assertEqual(stats["overdue_tasks"], 1)
        self.assertTrue(any(item["mention_count"] >= 2 for item in stats["recurring_blockers"]))

    def test_legacy_summary_helpers_still_work(self):
        database.save_to_db("Legacy summary")
        rows = database.get_all_summaries()

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][1], "Legacy summary")


if __name__ == "__main__":
    unittest.main()
