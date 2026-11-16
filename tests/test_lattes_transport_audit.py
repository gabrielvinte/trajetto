"""Regressões do isolamento da coleta Lattes e da origem do currículo."""

import importlib.util
import os
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from backend.services import lattes_service
from config import BASE_DIR

source = BASE_DIR / "integrations/scriptLattes/scriptLattes/baixaLattes.py"
spec = importlib.util.spec_from_file_location("lattes_transport_under_test", source)
transport = importlib.util.module_from_spec(spec)
spec.loader.exec_module(transport)


class LattesTransportAuditTests(unittest.TestCase):
    def test_all_navigation_entrypoints_use_https(self):
        for url in (transport.URL, transport.URL_LATTES_ID10, transport.URL_LATTES_ID16):
            transport.require_secure_lattes_url(url.format("1234567890123456"))
        self.assertTrue(
            lattes_service.canonical_lattes_url("1234567890123456").startswith("https://")
        )

    def test_untrusted_redirect_is_rejected_before_script_or_data_collection(self):
        for url in (
            "http://lattes.cnpq.br/1234567890123456",
            "https://evil.example/profile",
            "https://lattes.cnpq.br.evil.example/profile",
            "https://lattes.cnpq.br@evil.example/profile",
            "https://lattes.cnpq.br:444/profile",
        ):
            with self.subTest(url=url):
                robot = object.__new__(transport.LattesRobot)
                robot.driver = Mock(current_url=url)
                with self.assertRaises(ValueError):
                    robot._execute_js({10: "K123456789", 16: "1234567890123456"})
                robot.driver.execute_script.assert_not_called()

    def test_collector_receives_no_application_secrets(self):
        variables = {
            "PATH": "synthetic-system-path",
            "TEMP": "synthetic-temp",
            "GOOGLE_CLIENT_SECRET": "private-google-secret",
            "SUPABASE_KEY": "private-db-key",
            "IFLOW_SECRET": "private-agent-secret",
            "LINKDAPI_KEY": "private-linkedin-key",
            "FLASK_SECRET_KEY": "private-session-key",
        }
        with patch.dict(os.environ, variables, clear=True):
            environment = lattes_service._subprocess_environment()
        self.assertEqual(
            environment,
            {"PATH": "synthetic-system-path", "TEMP": "synthetic-temp", "PYTHONUTF8": "1"},
        )

    def test_each_collection_has_a_private_temporary_cache(self):
        caches = []

        def execute(arguments, **kwargs):
            content = Path(arguments[2]).read_text(encoding="utf-8")
            cache_line = next(
                line
                for line in content.splitlines()
                if line.startswith("global-diretorio_de_armazenamento_de_cvs")
            )
            cache = Path(cache_line.split("=", 1)[1].strip())
            self.assertEqual(cache.parent, Path(arguments[2]).parent)
            caches.append(cache)
            self.assertNotIn("GOOGLE_CLIENT_SECRET", kwargs["env"])
            return SimpleNamespace(returncode=0)

        with (
            patch.object(lattes_service.subprocess, "run", side_effect=execute),
            patch.object(
                lattes_service,
                "_load_generated_json",
                return_value=({"nome": "Pessoa Teste"}, Path("test.json")),
            ),
        ):
            for _ in range(2):
                lattes_service.run_script_lattes("1234567890123456", "Pessoa Teste")
        self.assertNotEqual(caches[0], caches[1])
        self.assertTrue(all(not cache.parent.exists() for cache in caches))


if __name__ == "__main__":
    unittest.main()
