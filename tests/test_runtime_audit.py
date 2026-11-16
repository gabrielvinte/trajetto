"""Testes da fronteira HTTP, limites de recursos e proteção de diagnósticos."""

import copy
import io
import logging
import runpy
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fixtures import ANALYSIS, authenticated_client

from backend import routes
from backend.routes import alunos_routes, relatorios_routes
from backend.runtime_security import SafeDiagnosticFilter, persistent_session_secret
from config import BASE_DIR


class RuntimeBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.client = authenticated_client(self)
        self.record = {
            "student_name": "Pessoa de Teste",
            "extracted_content": copy.deepcopy(ANALYSIS),
        }

    def test_ambiguous_nonfinite_deep_and_malformed_json_never_reaches_storage(self):
        attacks = [
            '{"student_name":"Primeiro","student_name":"Segundo"}',
            '{"student_name":"Teste","raw_data":{"score":NaN}}',
            '{"student_name":"Teste","raw_data":{"score":Infinity}}',
            '{"student_name":"Teste","raw_data":{"score":-Infinity}}',
            '{"student_name":"Teste","raw_data":{"score":1e999}}',
            '{"student_name":"Teste","raw_data":' + "[" * 40 + "0" + "]" * 40 + "}",
            '{"student_name":"Teste","raw_data":' + "[" * 2000 + "0" + "]" * 2000 + "}",
            '{"student_name":"Teste","raw_data":{"a":1,"a":2}}',
            '{"raw_data":[' + ",".join(["0"] * 100_001) + "]}",
            '["unexpected-array"]',
            '{"student_name":',
        ]
        with patch.object(alunos_routes, "save_egresso") as save:
            for attack in attacks:
                with self.subTest(attack=attack[:100]):
                    response = self.client.post(
                        "/api/save", data=attack, content_type="application/json"
                    )
                    self.assertEqual(response.status_code, 400)
            save.assert_not_called()

    def test_body_size_limit_preserves_413_without_touching_storage(self):
        with patch.object(alunos_routes, "save_egresso") as save:
            response = self.client.post(
                "/api/save", data=b"x" * (8 * 1024 * 1024 + 1), content_type="application/json"
            )
        self.assertEqual(response.status_code, 413)
        save.assert_not_called()

    def test_pdf_rejects_invalid_structures_and_excessive_input_before_rendering(self):
        with patch.object(relatorios_routes, "build_egresso_pdf") as render:
            for payload in (
                [],
                {"extracted_content": []},
                {"extracted_content": {"certificacoes": [42]}},
            ):
                result = self.client.post("/api/relatorio/egresso/pdf", json=payload)
                self.assertEqual(result.status_code, 400)
            result = self.client.post(
                "/api/relatorio/egresso/pdf", json={"raw_data": {"text": "x" * (1024 * 1024)}}
            )
            self.assertEqual(result.status_code, 413)
            render.assert_not_called()

    def test_pdf_rate_limit_blocks_excess_and_does_not_render_again(self):
        with patch.object(
            relatorios_routes, "build_egresso_pdf", return_value=(b"%PDF-test", "test.pdf")
        ) as render:
            for _ in range(20):
                response = self.client.post("/api/relatorio/egresso/pdf", json=self.record)
                self.assertEqual(response.status_code, 200)
            blocked = self.client.post("/api/relatorio/egresso/pdf", json=self.record)
            self.assertEqual(blocked.status_code, 429)
            self.assertEqual(render.call_count, 20)

    def test_pdf_concurrency_limit_fails_promptly_and_releases_after_error(self):
        slots = threading.BoundedSemaphore(1)
        slots.acquire()
        with (
            patch.object(routes, "_pdf_slots", slots),
            patch.object(relatorios_routes, "build_egresso_pdf") as render,
        ):
            busy = self.client.post("/api/relatorio/egresso/pdf", json=self.record)
            self.assertEqual(busy.status_code, 429)
            render.assert_not_called()
            slots.release()
            render.side_effect = RuntimeError("synthetic provider detail must stay private")
            failure = self.client.post("/api/relatorio/egresso/pdf", json=self.record)
            self.assertEqual(failure.status_code, 500)
            self.assertNotIn(b"synthetic provider", failure.data)
            self.assertTrue(slots.acquire(blocking=False))
            slots.release()
            render.side_effect = None
            render.return_value = (b"%PDF-test", "test.pdf")
            self.assertEqual(
                self.client.post("/api/relatorio/egresso/pdf", json=self.record).status_code, 200
            )

    def test_delete_never_serializes_database_exception(self):
        with patch.object(
            alunos_routes, "delete_egresso", side_effect=RuntimeError("private-database-secret")
        ):
            response = self.client.delete("/api/students/synthetic-id")
        self.assertEqual(response.status_code, 503)
        self.assertNotIn(b"private-database-secret", response.data)
        self.assertEqual(response.headers["Cache-Control"], "no-store")

    def test_sensitive_files_are_not_served_as_static_assets(self):
        for path in (
            "/.env",
            "/data/access.sqlite3",
            "/static/../.env",
            "/static/%2e%2e/data/access.sqlite3",
        ):
            with self.subTest(path=path):
                result = self.client.get(path)
                self.assertEqual(result.status_code, 404)


class DiagnosticAndBootstrapTests(unittest.TestCase):
    def test_diagnostics_redact_credentials_callback_and_exception_messages(self):
        output = io.StringIO()
        handler = logging.StreamHandler(output)
        logger = logging.Logger("isolated-diagnostic")
        logger.addHandler(handler)
        logger.addFilter(SafeDiagnosticFilter(["configured-private-value"]))
        logger.warning(
            "GET /api/auth/google/callback?code=private-code&state=private-state HTTP/1.1"
        )
        logger.warning("key=%s\nforged-line", "configured-private-value")
        logger.warning("Authorization=Bearer secret-token")
        try:
            raise RuntimeError("email=person@example.org secret=third-party-secret")
        except RuntimeError:
            logger.exception("Falha na integração")
        result = output.getvalue()
        for private in (
            "private-code",
            "private-state",
            "configured-private-value",
            "secret-token",
            "person@example.org",
            "third-party-secret",
        ):
            self.assertNotIn(private, result)
        self.assertIn("RuntimeError", result)
        self.assertIn("test_runtime_audit.py:", result)
        self.assertIn("\\nforged-line", result)

    def test_session_key_creation_is_atomic_between_processes(self):
        script = """
import hashlib, sys
from pathlib import Path
from backend.runtime_security import persistent_session_secret
key=persistent_session_secret(Path(sys.argv[1]))
print(hashlib.sha256(key.encode()).hexdigest())
"""
        with tempfile.TemporaryDirectory() as directory:
            processes = [
                subprocess.Popen(
                    [sys.executable, "-c", script, directory],
                    cwd=BASE_DIR,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                )
                for _ in range(3)
            ]
            try:
                hashes = []
                for process in processes:
                    output, error = process.communicate(timeout=30)
                    self.assertEqual(process.returncode, 0, error.decode(errors="replace"))
                    hashes.append(output.strip())
                self.assertEqual(len(set(hashes)), 1)
                self.assertGreaterEqual(len((Path(directory) / ".session-secret").read_text()), 32)
                self.assertEqual(len(list(Path(directory).glob("tmp*"))), 0)
            finally:
                for process in processes:
                    if process.poll() is None:
                        process.kill()
                        process.communicate()

    def test_existing_invalid_key_is_not_silently_replaced(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / ".session-secret"
            path.write_text("short", encoding="utf-8")
            with self.assertRaises(ValueError):
                persistent_session_secret(Path(directory))
            self.assertEqual(path.read_text(), "short")

    def test_entrypoint_uses_loopback_server_without_debugger_or_access_log(self):
        application = SimpleNamespace(config={"MAX_CONTENT_LENGTH": 8 * 1024 * 1024})
        with (
            patch("backend.create_app", return_value=application),
            patch("waitress.serve") as serve,
            patch("builtins.print"),
        ):
            runpy.run_path(str(BASE_DIR / "app.py"), run_name="__main__")
        self.assertEqual(serve.call_args.args, (application,))
        self.assertEqual(serve.call_args.kwargs["host"], "127.0.0.1")
        self.assertFalse(serve.call_args.kwargs["expose_tracebacks"])
        self.assertTrue(serve.call_args.kwargs["clear_untrusted_proxy_headers"])


if __name__ == "__main__":
    unittest.main()
