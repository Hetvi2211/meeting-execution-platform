import json
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("GEMINI_API_KEY", "test-key")

import app as app_module
import database


class AppRouteTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.original_db_path = database.DB_PATH
        database.DB_PATH = os.path.join(self.tmpdir.name, "app_test.db")

        database.init_db()
        app_module.DEFAULT_WORKSPACE = database.ensure_default_workspace_and_admin()

        app_module.app.config["TESTING"] = True
        app_module.app.secret_key = "test-secret"
        self.client = app_module.app.test_client()

        admin_username = os.getenv("DEFAULT_ADMIN_USERNAME", "admin")
        admin_password = os.getenv("DEFAULT_ADMIN_PASSWORD", "admin123")
        self.admin_user = database.authenticate_user(admin_username, admin_password)

    def tearDown(self):
        database.DB_PATH = self.original_db_path
        self.tmpdir.cleanup()

    def _guest_context(self):
        return {
            "id": None,
            "username": "guest",
            "role": "member",
            "workspace_id": app_module.DEFAULT_WORKSPACE["id"],
            "workspace_name": app_module.DEFAULT_WORKSPACE["name"],
        }

    def _login_as_admin(self):
        with self.client.session_transaction() as sess:
            sess["user_id"] = self.admin_user["id"]
            sess["csrf_token"] = "test-csrf"

    def _create_sample_meeting(self):
        parsed = {
            "summary": "Launch planning meeting summary.",
            "action_items": [
                {
                    "task": "Prepare landing page",
                    "owner": "Rahul",
                    "due_date": "2026-07-15",
                    "priority": "high",
                    "status": "Open",
                }
            ],
            "owners": [{"name": "Rahul", "responsibility": "Landing page"}],
            "decisions": ["Launch on Aug 15"],
            "risks": ["QA delay"],
            "blockers": ["Staging instability"],
        }

        return database.save_meeting_structured(
            transcript="sample transcript",
            parsed=parsed,
            user_context=self._guest_context(),
            title="Planning",
            followup_message="Follow-up",
        )

    def test_home_route_requires_login(self):
        response = self.client.get("/", follow_redirects=False)
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers.get("Location", ""))

    def test_home_get_loads_page_for_logged_in_user(self):
        self._login_as_admin()

        response = self.client.get("/")
        html = response.get_data(as_text=True)

        self.assertEqual(response.status_code, 200)
        self.assertIn("Meeting Summary Agent", html)
        self.assertIn("Generate Meeting Intelligence", html)

    def test_home_post_generates_and_renders_structured_sections(self):
        self._login_as_admin()

        fake_output = json.dumps(
            {
                "summary": "Project launch timeline was confirmed.",
                "action_items": [
                    {
                        "task": "Complete frontend testing",
                        "owner": "Hetvi",
                        "due_date": "2026-07-20",
                        "priority": "high",
                        "status": "Open",
                    }
                ],
                "owners": [{"name": "Hetvi", "responsibility": "Frontend testing"}],
                "decisions": ["Launch stays on Aug 15"],
                "risks": ["API performance risk"],
                "blockers": ["QA env setup pending"],
            }
        )

        with patch.object(
            app_module.model,
            "generate_content",
            return_value=SimpleNamespace(text=fake_output),
        ):
            response = self.client.post(
                "/",
                data={"transcript": "Dummy transcript"},
            )

        html = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn("Project launch timeline was confirmed.", html)
        self.assertIn("Complete frontend testing", html)
        self.assertIn("Launch stays on Aug 15", html)
        self.assertIn("QA env setup pending", html)

    def test_history_route_requires_login(self):
        response = self.client.get("/history", follow_redirects=False)
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers.get("Location", ""))

    def test_history_route_renders_saved_meetings(self):
        self._create_sample_meeting()
        self._login_as_admin()

        response = self.client.get("/history")
        html = response.get_data(as_text=True)

        self.assertEqual(response.status_code, 200)
        self.assertIn("Meeting Summary History", html)
        self.assertIn("Launch planning meeting summary", html)

    def test_action_item_status_update_flow(self):
        meeting_id = self._create_sample_meeting()
        meeting = database.get_meeting_detail(meeting_id, self._guest_context())
        item_id = meeting["action_items"][0]["id"]
        self._login_as_admin()

        response = self.client.post(
            f"/action-item/{item_id}/status",
            data={"status": "Done", "next": f"/meeting/{meeting_id}"},
            follow_redirects=True,
        )

        html = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn("Action item status updated", html)

        refreshed = database.get_meeting_detail(meeting_id, self._guest_context())
        self.assertEqual(refreshed["action_items"][0]["status"], "Done")

    def test_register_and_login_flow_from_login_page(self):
        register_response = self.client.post(
            "/login",
            data={
                "auth_mode": "register",
                "username": "member1",
                "password": "secret123",
                "confirm_password": "secret123",
                "workspace_name": "Marketing",
            },
            follow_redirects=True,
        )
        self.assertEqual(register_response.status_code, 200)
        self.assertIn("Account created", register_response.get_data(as_text=True))

        login_response = self.client.post(
            "/login",
            data={"auth_mode": "login", "username": "member1", "password": "secret123"},
            follow_redirects=True,
        )
        self.assertEqual(login_response.status_code, 200)
        self.assertIn("Logged in successfully", login_response.get_data(as_text=True))

    def test_register_route_redirects_to_login_mode(self):
        response = self.client.get("/register", follow_redirects=False)
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login?mode=register", response.headers.get("Location", ""))


class IntegrationWebhookTests(unittest.TestCase):
    def test_send_to_integration_rejects_localhost_webhook(self):
        payload = {
            "meeting_id": 1,
            "summary": "Summary",
            "action_items": [],
            "owners": [],
            "decisions": [],
            "risks": [],
            "blockers": [],
            "followup_message": "Follow-up",
        }

        with patch.dict(os.environ, {"SLACK_WEBHOOK_URL": "http://127.0.0.1:9000/slack"}, clear=False):
            success, message = app_module.send_to_integration("slack", payload)

        self.assertFalse(success)
        self.assertIn("points to a local address", message)

    def test_send_to_integration_posts_slack_text_payload(self):
        payload = {
            "meeting_id": 2,
            "summary": "Launch summary",
            "action_items": [],
            "owners": [],
            "decisions": [],
            "risks": [],
            "blockers": [],
            "followup_message": "Team follow-up",
        }
        captured = {}

        class _Response:
            status = 200

            def read(self):
                return b"ok"

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

        def fake_urlopen(req, timeout=0):
            captured["url"] = req.full_url
            captured["timeout"] = timeout
            captured["body"] = json.loads(req.data.decode("utf-8"))
            return _Response()

        with patch.dict(
            os.environ,
            {"SLACK_WEBHOOK_URL": "https://hooks.slack.com/services/T000/B000/XXX"},
            clear=False,
        ):
            with patch.object(app_module.url_request, "urlopen", side_effect=fake_urlopen):
                success, message = app_module.send_to_integration("slack", payload)

        self.assertTrue(success)
        self.assertIn("HTTP 200", message)
        self.assertEqual(captured["url"], "https://hooks.slack.com/services/T000/B000/XXX")
        self.assertEqual(captured["timeout"], 10)
        self.assertEqual(captured["body"], {"text": "Team follow-up"})


if __name__ == "__main__":
    unittest.main()
