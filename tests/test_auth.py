import base64
import hashlib
import json
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from google.auth import crypt, jwt

from backend import create_app, google_auth
from backend.auth import AccessError, AccessStore


class AccessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.signer = crypt.RSASigner.from_string(
            key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        )
        cls.public_key = (
            key.public_key()
            .public_bytes(
                serialization.Encoding.PEM,
                serialization.PublicFormat.SubjectPublicKeyInfo,
            )
            .decode()
        )

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.app = create_app(
            {
                "TESTING": True,
                "SECRET_KEY": "test-secret",
                "AUTH_DB_PATH": Path(self.directory.name) / "auth.sqlite3",
                "GOOGLE_CLIENT_ID": "test-client",
                "GOOGLE_CLIENT_SECRET": "test-secret-google",
                "GOOGLE_OWNER_EMAIL": "owner@example.org",
                "PUBLIC_ORIGIN": "http://localhost",
                "APP_ENV": "development",
                "SESSION_COOKIE_SECURE": False,
            }
        )
        self.store = self.app.extensions["access_store"]
        self.client = self.app.test_client()

    def mutation(self, client, method, path, data=None):
        token = client.get("/api/auth/session").get_json()["csrf_token"]
        return getattr(client, method)(path, json=data or {}, headers={"X-CSRF-Token": token})

    def sign_in(self, client, user_id):
        with client.session_transaction() as session:
            session["access_token"] = self.store.create_session(user_id, 1)
            session["csrf_token"] = "test-csrf"

    def owner(self):
        user_id = self.store.provision_owner("Owner", "owner@example.org")
        self.sign_in(self.client, user_id)
        return self.store.user(user_id)

    def member(self, role="admin", email="person@example.org"):
        result = self.mutation(
            self.client,
            "post",
            "/api/users",
            {
                "name": "Test Person",
                "email": email,
                "role_id": role,
            },
        )
        self.assertEqual(result.status_code, 201, result.get_json())
        user = result.get_json()["user"]
        client = self.app.test_client()
        self.sign_in(client, user["id"])
        return user, client

    def start(self, client=None):
        client = client or self.client
        result = self.mutation(client, "post", "/api/auth/google/start")
        self.assertEqual(result.status_code, 200, result.get_json())
        parsed = urlsplit(result.get_json()["authorization_url"])
        self.assertEqual(parsed.netloc, "accounts.google.com")
        return {key: values[0] for key, values in parse_qs(parsed.query).items()}

    def callback(self, params, updates=None, client=None, signature_invalid=False):
        now = int(time.time())
        claims = {
            "iss": "https://accounts.google.com",
            "aud": "test-client",
            "azp": "test-client",
            "sub": "google-owner-subject",
            "iat": now,
            "exp": now + 300,
            "nonce": params["nonce"],
            "name": "Owner",
            "email": "owner@example.org",
            "email_verified": True,
            "hd": "example.org",
            **(updates or {}),
        }
        token = jwt.encode(self.signer, claims, key_id="test-key").decode()
        if signature_invalid:
            head, payload, signature = token.split(".")
            raw = bytearray(base64.urlsafe_b64decode(signature + "=="))
            raw[0] ^= 1
            token = head + "." + payload + "." + base64.urlsafe_b64encode(raw).rstrip(b"=").decode()
        certificate_request = Mock(
            return_value=SimpleNamespace(
                status=200,
                data=json.dumps({"test-key": self.public_key}).encode(),
            )
        )
        with (
            patch.object(
                google_auth.requests,
                "post",
                return_value=SimpleNamespace(
                    status_code=200,
                    json=lambda: {"id_token": token},
                ),
            ) as post,
            patch.object(google_auth, "Request", return_value=certificate_request),
        ):
            result = (client or self.client).get(
                "/api/auth/google/callback",
                query_string={
                    "state": params["state"],
                    "code": "single-use-code",
                },
            )
        return result, post

    def test_google_bootstrap_only_authorizes_configured_owner(self):
        params = self.start()
        result, post = self.callback(params)
        self.assertEqual(result.location, "/#/relatorios")
        user = self.client.get("/api/auth/session").get_json()["user"]
        self.assertTrue(user["is_owner"])
        self.assertEqual(user["auth_provider"], "google")
        self.assertTrue(user["google_connected"])
        self.assertEqual(
            post.call_args.kwargs["data"]["redirect_uri"],
            "http://localhost/api/auth/google/callback",
        )
        self.assertFalse(post.call_args.kwargs["allow_redirects"])
        verifier = post.call_args.kwargs["data"]["code_verifier"]
        challenge = (
            base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
            .rstrip(b"=")
            .decode()
        )
        self.assertEqual(challenge, params["code_challenge"])
        self.assertEqual(params["code_challenge_method"], "S256")
        self.assertEqual(params["scope"], "openid email profile")
        with self.store.connection() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM oauth_transactions").fetchone()[0], 0)

    def test_google_rejects_bad_signed_claims_and_tampered_signatures(self):
        for changes in [
            {"aud": "other-client"},
            {"iss": "https://evil.example.org"},
            {"exp": int(time.time()) - 100},
            {"iat": int(time.time()) + 600},
            {"nonce": "wrong"},
            {"azp": "other-client"},
            {"email_verified": False},
            {"sub": ""},
            {"email": "intruder@example.org"},
            {"hd": None},
        ]:
            with self.subTest(changes=changes):
                params = self.start()
                result, _ = self.callback(params, changes)
                self.assertIn("auth_error=", result.location)
                self.assertIsNone(self.client.get("/api/auth/session").get_json()["user"])
        result, _ = self.callback(self.start(), signature_invalid=True)
        self.assertIn("auth_error=", result.location)

    def test_google_state_is_bound_to_browser_expires_and_is_single_use(self):
        params = self.start()
        stranger = self.app.test_client()
        result, post = self.callback(params, client=stranger)
        self.assertIn("auth_error=expired", result.location)
        post.assert_not_called()
        result, _ = self.callback(params)
        self.assertEqual(result.location, "/#/relatorios")
        replay, post = self.callback(params)
        self.assertIn("auth_error=expired", replay.location)
        post.assert_not_called()
        params = self.start()
        with self.store.connection() as db:
            db.execute("UPDATE oauth_transactions SET expires_at=0")
        result, post = self.callback(params)
        self.assertIn("auth_error=expired", result.location)
        post.assert_not_called()

    def test_cancelled_and_failed_google_exchange_never_creates_session(self):
        params = self.start()
        result = self.client.get(
            "/api/auth/google/callback",
            query_string={
                "state": params["state"],
                "error": "access_denied",
            },
        )
        self.assertIn("auth_error=cancelled", result.location)
        params = self.start()
        with patch.object(
            google_auth.requests, "post", return_value=SimpleNamespace(status_code=400)
        ):
            result = self.client.get(
                "/api/auth/google/callback",
                query_string={"state": params["state"], "code": "invalid"},
            )
        self.assertIn("auth_error=provider", result.location)
        self.assertIsNone(self.client.get("/api/auth/session").get_json()["user"])

    def test_unconfigured_google_has_no_password_fallback(self):
        self.app.config["GOOGLE_CLIENT_ID"] = ""
        self.assertEqual(
            self.mutation(self.client, "post", "/api/auth/google/start").status_code, 503
        )
        for path in ["/api/auth/login", "/api/auth/setup", "/api/auth/password"]:
            self.assertNotEqual(self.mutation(self.client, "post", path).status_code, 200)
        self.assertFalse(self.store.has_owner())

    def test_anonymous_data_and_mutations_are_blocked(self):
        for path in [
            "/api/students",
            "/api/relatorio",
            "/api/relatorio/pdf",
            "/api/status",
            "/api/users",
            "/api/roles",
            "/api/students/test/pdf",
        ]:
            self.assertEqual(self.client.get(path).status_code, 401)
        self.assertEqual(self.client.post("/api/save", json={}).status_code, 403)

    def test_admin_cannot_manage_people_or_promote_self(self):
        self.owner()
        user, client = self.member()
        for path in ["/api/users", "/api/roles", "/api/audit"]:
            self.assertEqual(client.get(path).status_code, 403)
        self.assertEqual(
            self.mutation(
                client, "patch", f"/api/users/{user['id']}", {"role_id": "owner"}
            ).status_code,
            403,
        )

    def test_ownership_and_management_permissions_cannot_be_granted(self):
        owner = self.owner()
        for data in [{"active": False}, {"role_id": "admin"}, {"email": "other@example.org"}]:
            self.assertEqual(
                self.mutation(self.client, "patch", f"/api/users/{owner['id']}", data).status_code,
                403,
            )
        result = self.mutation(
            self.client,
            "post",
            "/api/users",
            {"name": "Other", "email": "other@example.org", "role_id": "owner"},
        )
        self.assertEqual(result.status_code, 403)
        for path in ["/api/roles", "/api/roles/owner"]:
            method = "post" if path == "/api/roles" else "patch"
            self.assertEqual(
                self.mutation(
                    self.client, method, path, {"name": "Test", "permissions": ["users.manage"]}
                ).status_code,
                403,
            )

    def test_role_changes_and_suspension_revoke_sessions(self):
        self.owner()
        user, client = self.member()
        self.assertEqual(
            self.mutation(
                self.client, "patch", f"/api/users/{user['id']}", {"role_id": "viewer"}
            ).status_code,
            200,
        )
        self.assertIsNone(client.get("/api/auth/session").get_json()["user"])
        self.sign_in(client, user["id"])
        self.assertEqual(self.mutation(client, "post", "/api/execute").status_code, 403)
        self.mutation(self.client, "patch", f"/api/users/{user['id']}", {"active": False})
        self.assertIsNone(client.get("/api/auth/session").get_json()["user"])
        with self.assertRaises(AccessError):
            self.store.google_identity(
                {
                    "email": user["email"],
                    "email_verified": True,
                    "hd": "example.org",
                    "sub": "user-sub",
                }
            )

    def test_role_permissions_apply_immediately_and_exports_do_not_grant_student_access(self):
        self.owner()
        user, client = self.member()
        self.mutation(
            self.client,
            "patch",
            "/api/roles/admin",
            {"name": "Admin", "permissions": ["reports.export"]},
        )
        permissions = client.get("/api/auth/session").get_json()["user"]["permissions"]
        self.assertEqual(set(permissions), {"reports.read", "reports.export"})
        for path in ["/api/students", "/api/students/known-id/pdf"]:
            self.assertEqual(client.get(path).status_code, 403)
        self.assertEqual(
            self.mutation(client, "post", "/api/relatorio/egresso/pdf").status_code, 403
        )

    def test_google_subject_cannot_be_rebound_or_email_changed_after_linking(self):
        self.owner()
        user, _ = self.member()
        claims = {
            "email": user["email"],
            "email_verified": True,
            "hd": "example.org",
            "sub": "user-sub",
        }
        self.assertEqual(self.store.google_identity(claims), user["id"])
        with self.assertRaises(AccessError):
            self.store.google_identity({**claims, "sub": "another-sub"})
        with self.assertRaises(AccessError):
            self.store.google_identity({**claims, "email": "another@example.org"})
        result = self.mutation(
            self.client, "patch", f"/api/users/{user['id']}", {"email": "another@example.org"}
        )
        self.assertEqual(result.status_code, 409)

    def test_csrf_foreign_origin_and_fetch_site_are_rejected(self):
        self.owner()
        self.assertEqual(self.client.post("/api/auth/logout", json={}).status_code, 403)
        token = self.client.get("/api/auth/session").get_json()["csrf_token"]
        for extra in [
            {"Origin": "https://evil.example.org"},
            {"Origin": "https://localhost"},
            {"Sec-Fetch-Site": "cross-site"},
        ]:
            result = self.client.post(
                "/api/auth/logout", json={}, headers={"X-CSRF-Token": token, **extra}
            )
            self.assertEqual(result.status_code, 403)

    def test_rate_limit_session_expiry_logout_and_security_headers(self):
        for _ in range(20):
            self.start()
        self.assertEqual(
            self.mutation(self.client, "post", "/api/auth/google/start").status_code, 429
        )
        self.owner()
        response = self.client.get("/api/auth/session")
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertIn("frame-ancestors 'none'", response.headers["Content-Security-Policy"])
        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
        with self.store.connection() as db:
            db.execute("UPDATE sessions SET expires_at=0")
        self.assertEqual(self.client.get("/api/students").status_code, 401)
        user = self.store.users(1, 25, "")["users"][0]
        self.sign_in(self.client, user["id"])
        self.assertEqual(self.mutation(self.client, "post", "/api/auth/logout").status_code, 200)
        self.assertIsNone(self.client.get("/api/auth/session").get_json()["user"])
        self.assertEqual(
            self.client.get("/api/users", headers={"Host": "evil.example.org"}).status_code, 400
        )

    def test_migration_removes_passwords_and_revokes_legacy_sessions(self):
        path = Path(self.directory.name) / "legacy.sqlite3"
        with sqlite3.connect(path) as db:
            db.executescript("""
                CREATE TABLE users (id TEXT PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL, role_id TEXT NOT NULL, active INTEGER NOT NULL,
                    must_change_password INTEGER NOT NULL, created_at INTEGER NOT NULL);
                INSERT INTO users VALUES ('owner','Owner','owner@example.org','old-hash','owner',1,0,1);
                CREATE TABLE sessions (id TEXT PRIMARY KEY, user_id TEXT, expires_at INTEGER);
                INSERT INTO sessions VALUES ('legacy','owner',9999999999);
            """)
        db.close()
        migrated = AccessStore(path)
        with migrated.connection() as db:
            columns = {row["name"] for row in db.execute("PRAGMA table_info(users)")}
            self.assertNotIn("password_hash", columns)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0], 0)
        self.assertEqual(migrated.user("owner")["email"], "owner@example.org")
        self.assertNotIn("google_subject", str(migrated.users(1, 25, "")))


if __name__ == "__main__":
    unittest.main()
