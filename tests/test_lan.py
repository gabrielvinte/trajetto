import asyncio
import io
import socket
import ssl
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stdout
from datetime import UTC, datetime, timedelta
from ipaddress import ip_address
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import asyncssh
import requests
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from hypercorn.asyncio import serve
from hypercorn.middleware import AsyncioWSGIMiddleware

import serve_lan
from serve_lan_tunnel import listen_tunnel


class LanTunnelTests(unittest.IsolatedAsyncioTestCase):
    async def test_key_mode_authenticates_only_the_authorized_client_key(self):
        host_key = asyncssh.generate_private_key("ssh-ed25519")
        client_key = asyncssh.generate_private_key("ssh-ed25519")
        other_key = asyncssh.generate_private_key("ssh-ed25519")
        options = {
            "username": "trajetto",
            "known_hosts": ([host_key.convert_to_public()], [], []),
            "agent_path": None,
        }
        async with await listen_tunnel(
            "127.0.0.1", 0, host_key, "", 5000, client_key=client_key.convert_to_public()
        ) as server:
            port = server.get_port()
            with self.assertRaises(asyncssh.PermissionDenied):
                await asyncssh.connect("127.0.0.1", port, client_keys=[other_key], **options)
            with self.assertRaises(asyncssh.PermissionDenied):
                await asyncssh.connect(
                    "127.0.0.1", port, preferred_auth=["password"], password="unused", **options
                )
            async with asyncssh.connect(
                "127.0.0.1", port, client_keys=[client_key], **options
            ) as connection:
                self.assertFalse(connection.is_closed())

    async def test_tunnel_forwards_only_to_the_local_application(self):
        async def web(reader, writer):
            try:
                await reader.readuntil(b"\r\n\r\n")
                writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nOK")
                await writer.drain()
            finally:
                writer.close()
                await writer.wait_closed()

        key = asyncssh.generate_private_key("ssh-ed25519")
        async with await asyncio.start_server(web, "127.0.0.1", 0) as app:
            port = app.sockets[0].getsockname()[1]
            options = {
                "username": "trajetto",
                "known_hosts": ([key.convert_to_public()], [], []),
                "client_keys": None,
            }
            async with await listen_tunnel("127.0.0.2", port, key, "test-password", port):
                with self.assertRaises(asyncssh.PermissionDenied):
                    await asyncssh.connect("127.0.0.2", port, password="wrong", **options)
                async with asyncssh.connect(
                    "127.0.0.2", port, password="test-password", **options
                ) as client:
                    with self.assertRaises(asyncssh.ChannelOpenError):
                        await client.create_session(asyncssh.SSHClientSession)
                    with self.assertRaises(asyncssh.ChannelOpenError):
                        await client.open_connection("127.0.0.1", port - 1)
                    reader, writer = await client.open_connection("127.0.0.1", port)
                    writer.write(b"GET /health HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")
                    self.assertTrue((await asyncio.wait_for(reader.read(), 5)).endswith(b"\r\nOK"))
                    writer.close()
                    await writer.wait_closed()


class LanDeploymentTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name)
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.keyfile = self.path / "private.key"
        self.keyfile.write_bytes(
            self.key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        )
        self.certfile = self.path / "fullchain.pem"
        self.ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Temporary test CA")])
        now = datetime.now(UTC)
        self.ca = (
            x509.CertificateBuilder()
            .subject_name(ca_name)
            .issuer_name(ca_name)
            .public_key(self.ca_key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(days=1))
            .not_valid_after(now + timedelta(days=2))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(
                x509.SubjectKeyIdentifier.from_public_key(self.ca_key.public_key()), critical=False
            )
            .sign(self.ca_key, hashes.SHA256())
        )
        self.ca_file = self.path / "test-ca.pem"
        self.ca_file.write_bytes(self.ca.public_bytes(serialization.Encoding.PEM))
        self.certificate()

    def certificate(self, hostname="trajetto.example.org", expired=False):
        now = datetime.now(UTC)
        cert = (
            x509.CertificateBuilder()
            .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, hostname)]))
            .issuer_name(self.ca.subject)
            .public_key(self.key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(days=1))
            .not_valid_after(now - timedelta(seconds=1) if expired else now + timedelta(days=1))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(
                x509.SubjectAlternativeName(
                    [
                        x509.DNSName(hostname),
                        x509.IPAddress(ip_address("127.0.0.1")),
                    ]
                ),
                critical=False,
            )
            .add_extension(
                x509.SubjectKeyIdentifier.from_public_key(self.key.public_key()), critical=False
            )
            .add_extension(
                x509.AuthorityKeyIdentifier.from_issuer_public_key(self.ca_key.public_key()),
                critical=False,
            )
            .sign(self.ca_key, hashes.SHA256())
        )
        self.certfile.write_bytes(
            cert.public_bytes(serialization.Encoding.PEM)
            + self.ca.public_bytes(serialization.Encoding.PEM)
        )

    def configuration(self, bind="172.16.2.214", port=443, hostname="trajetto.example.org"):
        return serve_lan.build_configuration(hostname, bind, port, self.certfile, self.keyfile)

    def test_only_explicit_private_bind_and_dns_hostname_are_accepted(self):
        for hostname in (
            "172.16.2.214",
            "trajetto.local",
            "http://trajetto.example.org",
            "a.example.org/path",
            "a.example.org:443",
            "a..example.org",
        ):
            with self.subTest(hostname=hostname), self.assertRaises(ValueError):
                self.configuration(hostname=hostname)
        for bind in ("0.0.0.0", "8.8.8.8", "169.254.10.5", "localhost"):
            with self.subTest(bind=bind), self.assertRaises(ValueError):
                self.configuration(bind=bind)
        origin, config = self.configuration()
        self.assertEqual(origin, "https://trajetto.example.org")
        self.assertEqual(config.bind, ["172.16.2.214:443"])
        self.assertEqual(config.insecure_bind, [])
        self.assertIsNone(config.accesslog)
        self.assertEqual(config.workers, 1)
        self.assertGreaterEqual(config.create_ssl_context().minimum_version, ssl.TLSVersion.TLSv1_2)

    def test_wrong_name_expired_certificate_and_wrong_key_fail_before_serving(self):
        with self.assertRaises(ValueError):
            self.configuration(hostname="other.example.org")
        self.certificate(expired=True)
        with self.assertRaises(ValueError):
            self.configuration()
        self.certificate()
        other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.keyfile.write_bytes(
            other.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        )
        with self.assertRaises(ValueError):
            self.configuration()

    def test_wildcard_matches_only_one_dns_label(self):
        self.certificate(hostname="*.example.org")
        self.configuration()
        with self.assertRaises(ValueError):
            self.configuration(hostname="nested.trajetto.example.org")

    def test_check_mode_does_not_start_server_or_open_ports(self):
        args = [
            "serve_lan.py",
            "--hostname",
            "trajetto.example.org",
            "--bind",
            "172.16.2.214",
            "--cert",
            str(self.certfile),
            "--key",
            str(self.keyfile),
            "--check",
        ]
        with (
            patch("sys.argv", args),
            patch.object(serve_lan, "serve") as server,
            patch.object(serve_lan.socket, "socket") as sockets,
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(serve_lan.main(), 0)
        server.assert_not_called()
        sockets.assert_not_called()

    def test_real_tls_keeps_google_callback_csrf_cookies_and_permissions(self):
        with socket.socket() as reservation:
            reservation.bind(("127.0.0.1", 0))
            port = reservation.getsockname()[1]
        origin, config = self.configuration(bind="127.0.0.1", port=port)
        app = serve_lan.create_network_app(
            origin,
            TESTING=True,
            SECRET_KEY="x" * 48,
            AUTH_DB_PATH=self.path / "auth.sqlite3",
            GOOGLE_CLIENT_ID="test-client",
            GOOGLE_CLIENT_SECRET="test-secret",
            GOOGLE_OWNER_EMAIL="owner@example.org",
        )
        stop = threading.Event()
        errors = []

        async def shutdown():
            await asyncio.to_thread(stop.wait)

        def run():
            try:
                asyncio.run(
                    serve(
                        AsyncioWSGIMiddleware(app, max_body_size=8 * 1024 * 1024),
                        config,
                        shutdown_trigger=shutdown,
                    )
                )
            except Exception as error:
                errors.append(error)

        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        url = f"https://127.0.0.1:{port}"
        headers = {"Host": f"trajetto.example.org:{port}", "Connection": "close"}
        try:
            with requests.Session() as browser:
                browser.trust_env = False
                browser.verify = str(self.ca_file)
                deadline = time.monotonic() + 5
                while True:
                    try:
                        response = browser.get(
                            url + "/api/auth/session", headers=headers, timeout=1
                        )
                        break
                    except requests.ConnectionError:
                        if errors or time.monotonic() >= deadline:
                            raise
                        time.sleep(0.02)
                self.assertEqual(response.status_code, 200)
                for attribute in ("Secure", "HttpOnly", "SameSite=Lax"):
                    self.assertIn(attribute, response.headers["Set-Cookie"])
                self.assertIn("Strict-Transport-Security", response.headers)
                self.assertEqual(
                    browser.get(url + "/api/students", headers=headers, timeout=3).status_code, 401
                )
                self.assertEqual(
                    browser.get(
                        url + "/health",
                        headers={"Host": "evil.example.org", "Connection": "close"},
                        timeout=3,
                    ).status_code,
                    400,
                )
                self.assertEqual(
                    browser.post(
                        url + "/api/auth/google/start", json={}, headers=headers, timeout=3
                    ).status_code,
                    403,
                )
                start = browser.post(
                    url + "/api/auth/google/start",
                    json={},
                    headers={
                        **headers,
                        "Origin": origin,
                        "X-CSRF-Token": response.json()["csrf_token"],
                    },
                    timeout=3,
                )
                self.assertEqual(start.status_code, 200, start.text)
                query = parse_qs(urlsplit(start.json()["authorization_url"]).query)
                self.assertEqual(query["redirect_uri"], [origin + "/api/auth/google/callback"])
                self.assertEqual(query["code_challenge_method"], ["S256"])
        finally:
            stop.set()
            thread.join(timeout=8)
        self.assertFalse(thread.is_alive())
        self.assertFalse(errors, errors)


if __name__ == "__main__":
    unittest.main()
