"""Regressões de autorização, concorrência e validação da fronteira HTTP."""

import json
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from backend import create_app
from backend.auth import AccessError
from backend.security import is_same_origin, validate_origin


class AuthAuditTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.config = {
            "TESTING": True,
            "SECRET_KEY": "isolated-security-test-key",
            "AUTH_DB_PATH": Path(self.directory.name) / "access.sqlite3",
            "APP_ENV": "development",
            "PUBLIC_ORIGIN": "http://localhost",
            "GOOGLE_CLIENT_ID": "test-client",
            "GOOGLE_CLIENT_SECRET": "test-google-secret",
            "GOOGLE_OWNER_EMAIL": "owner@example.org",
            "SESSION_COOKIE_SECURE": False,
        }
        self.app = create_app(self.config)
        self.store = self.app.extensions["access_store"]
        self.owner = self.store.user(self.store.provision_owner("Owner", "owner@example.org"))
        self.member = self.store.save_user(
            self.owner,
            {"name": "Analyst", "email": "analyst@example.org", "role_id": "analyst"},
        )
        self.client = self.signed_client(self.owner["id"])

    def signed_client(self, user_id):
        client = self.app.test_client()
        with client.session_transaction() as session:
            session["access_token"] = self.store.create_session(user_id, 1)
            session["csrf_token"] = "audit-csrf-token"
        return client

    def test_legacy_management_permissions_never_authorize_nonowners(self):
        with self.store.connection() as db:
            db.execute(
                "UPDATE roles SET permissions=? WHERE id='analyst'",
                (json.dumps(["students.read", "users.manage", "roles.manage"]),),
            )
        client = self.signed_client(self.member["id"])
        public = client.get("/api/auth/session").get_json()["user"]
        self.assertEqual(public["permissions"], ["students.read"])
        for path in ("/api/users", "/api/roles", "/api/audit"):
            with self.subTest(path=path):
                self.assertEqual(client.get(path).status_code, 403)
        for method, path, payload in (
            ("post", "/api/users", {"name": "Injected", "email": "injected@example.org"}),
            ("patch", f"/api/users/{self.member['id']}", {"role_id": "admin"}),
            ("post", "/api/roles", {"name": "Injected", "permissions": ["students.delete"]}),
        ):
            result = getattr(client, method)(
                path, json=payload, headers={"X-CSRF-Token": "audit-csrf-token"}
            )
            self.assertEqual(result.status_code, 403)
        self.assertEqual(self.store.user(self.member["id"])["role_id"], "analyst")
        self.assertEqual(self.store.users(1, 25, "")["total"], 2)

    def test_store_rechecks_management_authority_from_database(self):
        forged_actor = {**self.member, "is_owner": True, "role_id": "owner"}
        for operation in (
            lambda: self.store.save_user(forged_actor, {"active": False}, self.owner["id"]),
            lambda: self.store.save_role(forged_actor, {"name": "Injected", "permissions": []}),
        ):
            with self.assertRaises(AccessError) as raised:
                operation()
            self.assertEqual(raised.exception.status, 403)
        self.assertTrue(self.store.user(self.owner["id"])["active"])

    def test_nonascii_and_oversized_csrf_values_fail_closed_without_logging_errors(self):
        for supplied in ("inválido", "x" * 129, "", "\x7f"):
            with (
                self.subTest(supplied=supplied[:20]),
                patch.object(self.app.logger, "exception") as log,
            ):
                result = self.client.post(
                    "/api/auth/logout", json={}, headers={"X-CSRF-Token": supplied}
                )
                self.assertEqual(result.status_code, 403)
                self.assertEqual(result.get_json()["code"], "CSRF_INVALID")
                log.assert_not_called()
        self.assertIsNotNone(self.client.get("/api/auth/session").get_json()["user"])

    def test_malformed_and_ambiguous_origins_fail_closed(self):
        for origin in (
            "http://[",
            "http://localhost:bad",
            "http://localhost:0",
            "http://localhost:65536",
            "http://user@localhost",
            "http://@localhost",
            "http://localhost/path",
            "http://localhost?anything",
            "http://localhost#anything",
            "http://localhost\\evil",
            "null",
            "https://localhost",
            "http://localhost.evil.test",
            " http://localhost",
        ):
            with self.subTest(origin=origin), patch.object(self.app.logger, "exception") as log:
                result = self.client.post(
                    "/api/auth/logout",
                    json={},
                    headers={"X-CSRF-Token": "audit-csrf-token", "Origin": origin},
                )
                self.assertEqual(result.status_code, 403)
                log.assert_not_called()
        self.assertIsNotNone(self.client.get("/api/auth/session").get_json()["user"])

    def test_origin_comparison_handles_default_ports_and_ipv6(self):
        for source, target in (
            ("http://localhost:80", "http://localhost/"),
            ("https://example.org", "https://example.org:443/"),
            ("http://[::1]:5000", "http://[::1]:5000/"),
        ):
            self.assertTrue(is_same_origin(source, target))
        self.assertFalse(is_same_origin("http://localhost:5001", "http://localhost:5000"))
        self.assertFalse(is_same_origin(None, "http://localhost"))

    def test_origin_configuration_rejects_parser_ambiguities(self):
        for origin in (
            "http://localhost:invalid",
            "http://localhost:65536",
            "http://localhost:0",
            "http://localhost\n",
            "http://localhost\t",
            "http://localhost\\",
            "https://@example.org",
            "https://[",
        ):
            with self.subTest(origin=origin), self.assertRaises(ValueError):
                validate_origin(origin)
        self.assertEqual(validate_origin("http://127.0.0.1:5000").port, 5000)
        self.assertEqual(validate_origin("https://example.org", production=True).scheme, "https")

    def test_unknown_deployment_mode_cannot_disable_production_checks(self):
        for environment in ("prodution", "staging", "", "Production"):
            with (
                self.subTest(environment=environment),
                self.assertRaisesRegex(ValueError, "APP_ENV"),
            ):
                create_app({**self.config, "APP_ENV": environment})

    @contextmanager
    def paused_user_read(self):
        """Pausa uma alteração após a leitura para forçar uma segunda escrita concorrente."""
        read = threading.Event()
        release = threading.Event()
        original = self.store.connection
        target_id = self.member["id"]

        class Cursor:
            def __init__(self, cursor):
                self.cursor = cursor

            def fetchone(self):
                row = self.cursor.fetchone()
                read.set()
                if not release.wait(5):
                    raise RuntimeError("O teste não liberou a transação")
                return row

        class Connection:
            def __init__(self, connection):
                self.connection = connection

            def execute(self, sql, parameters=()):
                cursor = self.connection.execute(sql, parameters)
                if (
                    threading.current_thread().name.startswith("first-writer")
                    and sql == "SELECT * FROM users WHERE id=?"
                    and parameters == (target_id,)
                ):
                    return Cursor(cursor)
                return cursor

        @contextmanager
        def connection():
            with original() as db:
                yield Connection(db)

        try:
            with patch.object(self.store, "connection", connection):
                yield read, release
        finally:
            release.set()

    def concurrent_update(self, first_change, second_operation):
        with self.paused_user_read() as (read, release):
            with (
                ThreadPoolExecutor(max_workers=1, thread_name_prefix="first-writer") as first_pool,
                ThreadPoolExecutor(
                    max_workers=1, thread_name_prefix="second-writer"
                ) as second_pool,
            ):
                first = first_pool.submit(
                    self.store.save_user, self.owner, first_change, self.member["id"]
                )
                try:
                    self.assertTrue(read.wait(3), "A primeira transação não iniciou")
                    started = threading.Event()

                    def second_write():
                        started.set()
                        return second_operation()

                    second = second_pool.submit(second_write)
                    self.assertTrue(started.wait(3))
                    with self.assertRaises(TimeoutError):
                        second.result(timeout=0.2)
                finally:
                    release.set()
                first.result(timeout=5)
                return second

    def test_email_update_and_google_linking_are_serialized(self):
        claims = {
            "email": self.member["email"],
            "email_verified": True,
            "hd": "example.org",
            "sub": "original-google-subject",
        }
        second = self.concurrent_update(
            {"email": "replacement@example.org"}, lambda: self.store.google_identity(claims)
        )
        with self.assertRaises(AccessError):
            second.result()
        stored = self.store.user(self.member["id"])
        self.assertEqual(stored["email"], "replacement@example.org")
        self.assertFalse(stored["google_connected"])

    def test_profile_edit_cannot_overwrite_concurrent_suspension(self):
        session_token = self.store.create_session(self.member["id"], 1)
        second = self.concurrent_update(
            {"name": "Updated Analyst"},
            lambda: self.store.save_user(self.owner, {"active": False}, self.member["id"]),
        )
        self.assertFalse(second.result()["active"])
        stored = self.store.user(self.member["id"])
        self.assertEqual(stored["name"], "Updated Analyst")
        self.assertFalse(stored["active"])
        self.assertIsNone(self.store.session_user(session_token))

    def test_sql_metacharacters_are_data_and_do_not_change_roles(self):
        name = "Analyst'); DELETE FROM users; --"
        result = self.client.patch(
            f"/api/users/{self.member['id']}",
            json={"name": name},
            headers={"X-CSRF-Token": "audit-csrf-token"},
        )
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.get_json()["user"]["name"], name)
        self.assertEqual(self.store.users(1, 25, "")["total"], 2)
        self.assertEqual(self.store.user(self.member["id"])["role_id"], "analyst")


if __name__ == "__main__":
    unittest.main()
