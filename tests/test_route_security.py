"""Matriz HTTP de autorização e regressões contra rotas esquecidas.

Handlers sentinela isolam a barreira de acesso, sem ler dados reais nem executar
integrações. Os demais testes da suíte exercitam os handlers e a persistência.
"""

import hashlib
import http.client
import itertools
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from waitress import create_server

from backend import create_app
from backend.auth import MANAGEMENT, PERMISSIONS

# Expectativas independentes da tabela de autorização da implementação.
PROTECTED = {
    "auth.logout": (),
    "auth.users": ("users.manage",),
    "auth.create_user": ("users.manage",),
    "auth.update_user": ("users.manage",),
    "auth.roles": ("roles.manage",),
    "auth.create_role": ("roles.manage",),
    "auth.update_role": ("roles.manage",),
    "auth.audit": ("users.manage",),
    "alunos.get_students": ("students.read",),
    "alunos.get_student": ("students.read",),
    "alunos.get_student_pdf": ("reports.export", "students.read"),
    "alunos.delete_student": ("students.delete",),
    "alunos.save_student": ("students.write",),
    "analises.create_analysis_route": ("analysis.run",),
    "analises.analysis_status": ("analysis.run",),
    "analises.latest_analysis_status": ("analysis.run",),
    "analises.clear_status": ("analysis.run",),
    "relatorios.get_relatorio": ("reports.read",),
    "relatorios.export_egresso_pdf": ("reports.export", "students.read"),
    "relatorios.export_relatorio_pdf": ("reports.export", "reports.read"),
}
PUBLIC = {
    "static",
    "pages.index",
    "health",
    "auth.get_session",
    "google_auth.start_google",
    "google_auth.google_callback",
}
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


class RouteSecurityTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.app = create_app(
            {
                "TESTING": True,
                "SECRET_KEY": "isolated-route-security-secret-key",
                "AUTH_DB_PATH": Path(directory.name) / "access.sqlite3",
                "APP_ENV": "development",
                "PUBLIC_ORIGIN": "http://localhost",
                "SESSION_COOKIE_SECURE": False,
                "GOOGLE_CLIENT_ID": "test-client",
                "GOOGLE_CLIENT_SECRET": "test-google-secret",
                "GOOGLE_OWNER_EMAIL": "owner@example.org",
            }
        )
        self.store = self.app.extensions["access_store"]
        self.owner_id = self.store.provision_owner("Owner", "owner@example.org")
        self.owner = self.store.user(self.owner_id)
        self.member = self.store.save_user(
            self.owner,
            {
                "name": "Member",
                "email": "member@example.org",
                "role_id": "viewer",
            },
        )
        network = patch(
            "requests.sessions.Session.send", side_effect=AssertionError("Unexpected network")
        )
        network.start()
        self.addCleanup(network.stop)

    def client(self, user_id=None):
        client = self.app.test_client()
        with client.session_transaction() as session:
            session["csrf_token"] = "route-security-csrf"
            if user_id:
                session["access_token"] = self.store.create_session(user_id, 1)
        return client

    def routes(self):
        adapter = self.app.url_map.bind("localhost")
        for rule in self.app.url_map.iter_rules():
            if rule.endpoint in PROTECTED:
                values = {argument: "security-probe-id" for argument in rule.arguments}
                path = rule.rule
                for argument, value in values.items():
                    path = path.replace("<" + argument + ">", value)
                for method in sorted(rule.methods):
                    # OPTIONS em um caminho com GET e DELETE resolve para a
                    # primeira regra correspondente, sem executar o handler.
                    endpoint, _ = adapter.match(path, method=method)
                    yield endpoint, path, method

    def sentinel_handlers(self):
        handlers = {endpoint: Mock(return_value=("", 204)) for endpoint in PROTECTED}
        patcher = patch.dict(self.app.view_functions, handlers)
        patcher.start()
        self.addCleanup(patcher.stop)
        return handlers

    def request(self, client, path, method, **kwargs):
        headers = {"X-CSRF-Token": "route-security-csrf", **kwargs.pop("headers", {})}
        return client.open(path, method=method, headers=headers, **kwargs)

    def test_every_registered_route_has_an_explicit_reviewed_policy(self):
        endpoints = {rule.endpoint for rule in self.app.url_map.iter_rules()}
        self.assertEqual(endpoints, PUBLIC | set(PROTECTED))

    def test_every_method_of_every_protected_route_rejects_anonymous_users(self):
        handlers = self.sentinel_handlers()
        client = self.client()
        for endpoint, path, method in self.routes():
            with self.subTest(endpoint=endpoint, path=path, method=method):
                self.assertEqual(self.request(client, path, method).status_code, 401)
        for handler in handlers.values():
            handler.assert_not_called()

    def test_all_64_business_permission_combinations_and_legacy_management_grants(self):
        self.sentinel_handlers()
        client = self.client(self.member["id"])
        business = sorted(set(PERMISSIONS) - MANAGEMENT)
        for flags in itertools.product((False, True), repeat=len(business)):
            granted = {permission for permission, enabled in zip(business, flags) if enabled}
            with self.store.connection() as db:
                db.execute(
                    "UPDATE roles SET permissions=? WHERE id='viewer'",
                    (json.dumps(sorted(granted | MANAGEMENT)),),
                )
            for endpoint, path, method in self.routes():
                required = set(PROTECTED[endpoint])
                expected = 403 if required & MANAGEMENT or not required <= granted else 204
                # OPTIONS é respondido pelo Flask, depois da mesma autorização.
                if expected == 204 and method == "OPTIONS":
                    expected = 200
                with self.subTest(
                    granted=sorted(granted), endpoint=endpoint, path=path, method=method
                ):
                    self.assertEqual(self.request(client, path, method).status_code, expected)

    def test_owner_can_use_every_explicitly_authorized_route_and_method(self):
        self.sentinel_handlers()
        client = self.client(self.owner_id)
        for endpoint, path, method in self.routes():
            with self.subTest(endpoint=endpoint, path=path, method=method):
                self.assertEqual(
                    self.request(client, path, method).status_code,
                    200 if method == "OPTIONS" else 204,
                )

    def test_unclassified_routes_fail_closed_inside_and_outside_api_and_auth(self):
        handler = Mock(spec=lambda: None, return_value={"sensitive": "route-leak-sentinel"})
        for path, endpoint in (
            ("/internal/probe", "unclassified"),
            ("/api/probe", "api_probe"),
            ("/api/auth/probe", "auth.unclassified"),
        ):
            self.app.add_url_rule(path, endpoint, handler, methods=["GET", "POST"])
        clients = [
            (self.client(), 401),
            (self.client(self.member["id"]), 403),
            (self.client(self.owner_id), 403),
        ]
        for client, expected in clients:
            for path in ("/internal/probe", "/api/probe", "/api/auth/probe"):
                for method in ("GET", "HEAD", "POST", "OPTIONS"):
                    with self.subTest(path=path, method=method, expected=expected):
                        result = self.request(client, path, method)
                        self.assertEqual(result.status_code, expected)
                        self.assertEqual(result.headers["Cache-Control"], "no-store")
        handler.assert_not_called()

    def test_route_alias_outside_api_cannot_skip_authentication_or_csrf(self):
        handler = Mock(return_value=("", 204))
        self.app.add_url_rule("/save-alias", "alunos.save_student", methods=["POST"])
        with patch.dict(self.app.view_functions, {"alunos.save_student": handler}):
            self.assertEqual(self.request(self.client(), "/save-alias", "POST").status_code, 401)
            client = self.client(self.owner_id)
            for headers in ({}, {"X-CSRF-Token": "wrong"}):
                self.assertEqual(client.post("/save-alias", headers=headers).status_code, 403)
            self.assertEqual(self.request(client, "/save-alias", "POST").status_code, 204)
        self.assertEqual(handler.call_count, 1)

    def test_csrf_and_cross_origin_rejection_covers_every_mutation(self):
        handlers = self.sentinel_handlers()
        client = self.client(self.owner_id)
        attacks = [
            {},
            {"X-CSRF-Token": "wrong"},
            {"X-CSRF-Token": "x" * 129},
            {"X-CSRF-Token": "route-security-csrf", "Origin": "null"},
            {"X-CSRF-Token": "route-security-csrf", "Origin": "https://evil.example"},
            {"X-CSRF-Token": "route-security-csrf", "Sec-Fetch-Site": "cross-site"},
        ]
        for endpoint, path, method in self.routes():
            if method in SAFE_METHODS:
                continue
            for headers in attacks:
                with self.subTest(endpoint=endpoint, method=method, headers=headers):
                    self.assertEqual(
                        client.open(path, method=method, headers=headers).status_code, 403
                    )
        for handler in handlers.values():
            handler.assert_not_called()

    def test_forged_headers_method_overrides_and_url_variations_never_authorize(self):
        handlers = self.sentinel_handlers()
        client = self.client()
        paths = [
            "/api/students",
            "/api/%73tudents",
            "/%61pi/students",
            "/api%2fstudents",
            "/api//students",
            "/api/students/",
            "/API/students",
            "/api/students;ignored",
            "/api/../api/students",
            "/api/students?access_token=fake&is_owner=true",
            "/api/users",
            "/api/roles",
            "/api/relatorio/pdf",
        ]
        headers = {
            "Authorization": "Bearer fake",
            "X-User-Id": self.owner_id,
            "X-Role": "owner",
            "X-Original-URL": "/api/students",
            "X-Rewrite-URL": "/api/users",
            "X-HTTP-Method-Override": "GET",
            "Forwarded": "for=127.0.0.1;host=localhost;proto=https",
            "X-Forwarded-For": "127.0.0.1",
        }
        for path in paths:
            for method in ("GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "TRACE"):
                with self.subTest(path=path, method=method):
                    result = self.request(
                        client, path, method, headers=headers, follow_redirects=True
                    )
                    self.assertIn(result.status_code, (400, 401, 403, 404, 405))
        for handler in handlers.values():
            handler.assert_not_called()

    def test_revoked_expired_suspended_and_deleted_sessions_block_all_routes(self):
        handlers = self.sentinel_handlers()
        for mode in ("revoked", "expired", "suspended", "deleted"):
            client = self.client(self.member["id"])
            with client.session_transaction() as session:
                token = session["access_token"]
            with self.store.connection() as db:
                if mode == "revoked":
                    db.execute(
                        "DELETE FROM sessions WHERE id=?",
                        (hashlib.sha256(token.encode()).hexdigest(),),
                    )
                elif mode == "expired":
                    db.execute("UPDATE sessions SET expires_at=0")
                elif mode == "suspended":
                    db.execute("UPDATE users SET active=0 WHERE id=?", (self.member["id"],))
                else:
                    db.execute("DELETE FROM sessions WHERE user_id=?", (self.member["id"],))
                    db.execute("DELETE FROM users WHERE id=?", (self.member["id"],))
            for endpoint, path, method in self.routes():
                with self.subTest(mode=mode, endpoint=endpoint, method=method):
                    self.assertEqual(self.request(client, path, method).status_code, 401)
            if mode == "suspended":
                with self.store.connection() as db:
                    db.execute("UPDATE users SET active=1 WHERE id=?", (self.member["id"],))
        for handler in handlers.values():
            handler.assert_not_called()

    def test_logout_replay_and_tampered_or_unsigned_cookies_do_not_restore_session(self):
        client = self.client(self.owner_id)
        cookie = client.get_cookie(self.app.config["SESSION_COOKIE_NAME"]).value
        self.assertEqual(self.request(client, "/api/auth/logout", "POST").status_code, 200)
        for value in (cookie, cookie + "tampered", "eyJpc19vd25lciI6dHJ1ZX0", "invalid"):
            replay = self.app.test_client()
            replay.set_cookie(self.app.config["SESSION_COOKIE_NAME"], value)
            for path in ("/api/students", "/api/users", "/api/status"):
                with self.subTest(cookie_type=value[-10:], path=path):
                    self.assertEqual(replay.get(path).status_code, 401)
                    self.assertEqual(replay.get(path).headers["Cache-Control"], "no-store")

    def test_real_waitress_http_rejects_anonymous_access_to_every_protected_method(self):
        handlers = self.sentinel_handlers()
        server = create_server(self.app, host="127.0.0.1", port=0, threads=2, map={})
        worker = threading.Thread(target=server.run, daemon=True)
        worker.start()
        connection = http.client.HTTPConnection("127.0.0.1", server.effective_port, timeout=5)
        try:
            connection.request("GET", "/api/auth/session")
            response = connection.getresponse()
            self.assertEqual(response.status, 200)
            cookie = response.getheader("Set-Cookie").split(";", 1)[0]
            token = json.loads(response.read())["csrf_token"]
            for endpoint, path, method in self.routes():
                with self.subTest(endpoint=endpoint, method=method, transport="Waitress HTTP"):
                    connection.request(
                        method, path, headers={"Cookie": cookie, "X-CSRF-Token": token}
                    )
                    response = connection.getresponse()
                    response.read()
                    self.assertEqual(response.status, 401)
                    self.assertEqual(response.getheader("Cache-Control"), "no-store")
        finally:
            connection.close()
            server.close()
            server.task_dispatcher.shutdown()
            worker.join(timeout=3)
        self.assertFalse(worker.is_alive())
        for handler in handlers.values():
            handler.assert_not_called()

    def test_public_bootstrap_exposes_no_user_data_and_google_start_still_requires_csrf(self):
        client = self.app.test_client()
        public = client.get("/api/auth/session")
        self.assertEqual(public.status_code, 200)
        self.assertEqual(
            set(public.get_json()), {"user", "google_enabled", "owner_configured", "csrf_token"}
        )
        self.assertIsNone(public.get_json()["user"])
        self.assertNotIn(self.owner["email"], public.get_data(as_text=True))
        self.assertEqual(client.get("/health").get_json(), {"status": "ok", "app": "Trajetto"})
        with client.get("/") as page:
            self.assertEqual(page.status_code, 200)
        for headers in (
            {},
            {"X-CSRF-Token": public.get_json()["csrf_token"], "Origin": "https://evil.example"},
        ):
            self.assertEqual(
                client.post("/api/auth/google/start", headers=headers).status_code, 403
            )
        self.assertEqual(
            client.get("/api/auth/google/callback?state=forged&code=forged").status_code, 303
        )
        self.assertEqual(client.get("/api/students").status_code, 401)


if __name__ == "__main__":
    unittest.main()
