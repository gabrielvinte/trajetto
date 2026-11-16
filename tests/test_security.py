import json
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from fixtures import STUDENT, authenticated_client

from backend import create_app
from backend.auth import AccessError
from backend.jobs import analysis_worker as jobs
from backend.services import agent_service
from config import BASE_DIR, settings


class IsolationTests(unittest.TestCase):
    def setUp(self):
        self.client = authenticated_client(self)
        for attribute in ("_statuses", "_latest_by_user", "_owners", "_deadlines"):
            patcher = patch.object(jobs, attribute, {})
            patcher.start()
            self.addCleanup(patcher.stop)
        thread = patch.object(jobs.threading, "Thread")
        thread.start()
        self.addCleanup(thread.stop)

    def test_status_and_clear_are_scoped_to_the_creator(self):
        owner = self.client.get("/api/auth/session").get_json()["user"]
        identifier = jobs.create_analysis(STUDENT, str(owner["id"]))
        store = self.client.application.extensions["access_store"]
        other = store.save_user(
            owner,
            {
                "name": "Other Analyst",
                "email": "other@example.org",
                "role_id": "analyst",
            },
        )
        other_client = self.client.application.test_client()
        with other_client.session_transaction() as session:
            session["access_token"] = store.create_session(other["id"], 1)
            session["csrf_token"] = "other-csrf"
        self.assertEqual(other_client.get(f"/api/analises/{identifier}/status").status_code, 404)
        self.assertEqual(other_client.get("/api/status").get_json()["status"], "idle")
        self.assertEqual(other_client.post("/api/clear", json={}).status_code, 200)
        own = self.client.get("/api/status").get_json()
        self.assertEqual(own["analysis_id"], identifier)
        self.assertEqual(self.client.get(f"/api/analises/{identifier}/status").status_code, 200)

    def test_analysis_limits_and_expiration(self):
        first = jobs.create_analysis(STUDENT, "user-0")
        with self.assertRaises(AccessError):
            jobs.create_analysis(STUDENT, "user-0")
        for index in range(1, 4):
            jobs.create_analysis(STUDENT, f"user-{index}")
        with self.assertRaises(AccessError):
            jobs.create_analysis(STUDENT, "user-5")
        jobs._set(first, running=False, status="completed")
        snapshot = jobs.get_status(first, "user-0")
        snapshot["student_data"]["name"] = "Tampered"
        self.assertEqual(jobs.get_status(first, "user-0")["student_data"]["name"], STUDENT["name"])
        jobs._deadlines[first] = 0
        self.assertEqual(jobs.get_status(first, "user-0"), {})
        self.assertEqual(jobs.get_latest_status("user-0")["status"], "idle")

    def test_invalid_input_does_not_start_a_connector_or_job(self):
        for data in [
            [],
            {"student_name": "A" * 121},
            {"student_name": "Name\nInjected", "linkedin_url": "profile"},
            {"student_name": "Name", "network_urls": "invalid"},
            {"student_name": "Name", "additional_networks": [{}] * 11},
            {"student_name": "Name", "linkedin_url": "https://linkedin.com.evil.org/in/test"},
            {"student_name": "Name", "linkedin_url": "https://linkedin.com@127.0.0.1/private"},
            {"student_name": "Name", "linkedin_url": "javascript:alert(1)"},
        ]:
            with self.subTest(data=data):
                response = self.client.post("/api/execute", json=data)
                self.assertEqual(response.status_code, 400)
        jobs.threading.Thread.assert_not_called()

    def test_plaintext_agent_transport_is_rejected_before_network_access(self):
        config = replace(settings, iflow_webhook_url="http://example.org/webhook")
        with (
            patch.object(agent_service, "settings", config),
            patch.object(agent_service.requests, "post") as post,
        ):
            with self.assertRaisesRegex(RuntimeError, "HTTPS"):
                agent_service.analyze_with_agent(STUDENT, {"LinkedIn": {"name": "Test"}})
        post.assert_not_called()


class DeploymentTests(unittest.TestCase):
    def test_production_rejects_insecure_configuration_and_sets_secure_cookies(self):
        with tempfile.TemporaryDirectory() as directory:
            config = {
                "TESTING": True,
                "APP_ENV": "production",
                "DEBUG": False,
                "SECRET_KEY": "a" * 48,
                "AUTH_DB_PATH": Path(directory) / "access.sqlite3",
                "PUBLIC_ORIGIN": "http://127.0.0.1:5000",
                "SESSION_COOKIE_SECURE": False,
            }
            with self.assertRaises(ValueError):
                create_app(config)
            config["PUBLIC_ORIGIN"] = "https://trajetto.example.org"
            with self.assertRaises(ValueError):
                create_app(config)
            config["SESSION_COOKIE_SECURE"] = True
            app = create_app(config)
            response = app.test_client().get(
                "/api/auth/session", base_url="https://trajetto.example.org"
            )
            self.assertEqual(response.status_code, 200)
            cookie = response.headers["Set-Cookie"]
            for attribute in ["Secure", "HttpOnly", "SameSite=Lax"]:
                self.assertIn(attribute, cookie)
            self.assertEqual(response.headers["Strict-Transport-Security"], "max-age=31536000")
            self.assertEqual(app.test_client().get("/health").status_code, 400)

    def test_separate_processes_preserve_all_local_writes(self):
        script = """
import sys
from dataclasses import replace
from pathlib import Path
from backend.repositories import aluno_repository as module
module.settings = replace(module.settings, supabase_url='', supabase_key='')
repository = module.AlunoRepository(Path(sys.argv[1]))
for index in range(20):
    repository.upsert_by_name({'id': sys.argv[2] + str(index), 'student_name': 'Test ' + sys.argv[2] + str(index)})
"""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "students.json"
            processes = [
                subprocess.Popen(
                    [sys.executable, "-c", script, str(path), prefix],
                    cwd=BASE_DIR,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                )
                for prefix in ("a", "b")
            ]
            try:
                for process in processes:
                    _, errors = process.communicate(timeout=30)
                    self.assertEqual(process.returncode, 0, errors.decode(errors="replace"))
                records = json.loads(path.read_text(encoding="utf-8"))
                self.assertEqual(len(records), 40)
                self.assertEqual(len({record["id"] for record in records}), 40)
            finally:
                for process in processes:
                    if process.poll() is None:
                        process.kill()
                        process.wait()


if __name__ == "__main__":
    unittest.main()
