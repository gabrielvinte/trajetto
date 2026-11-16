"""Regressões de segurança nas fronteiras com provedores externos e artefatos Lattes."""

import json
import os
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import requests
from fixtures import ANALYSIS, SOURCES, STUDENT, response

from backend.services import (
    agent_service,
    discovery_service,
    github_service,
    http_transport,
    lattes_service,
    linkedin_service,
    orcid_service,
)


class ResponseBoundaryTests(unittest.TestCase):
    def stream(self, chunks, headers=None):
        result = Mock(spec=requests.Response)
        result.headers = headers or {}
        result.iter_content.return_value = iter(chunks)
        return result

    def test_declared_oversize_is_rejected_without_reading_body(self):
        result = self.stream([], {"Content-Length": "17"})
        with patch.object(http_transport, "MAX_RESPONSE_BYTES", 16):
            with self.assertRaises(ValueError):
                http_transport.read_response_body(result)
        result.iter_content.assert_not_called()
        result.close.assert_called_once()

    def test_chunked_or_decompressed_response_cannot_exceed_limit(self):
        for headers in [{}, {"Content-Length": "1", "Content-Encoding": "gzip"}]:
            result = self.stream([b"a" * 8, b"b" * 9, b"unread"], headers)
            with patch.object(http_transport, "MAX_RESPONSE_BYTES", 16):
                with self.assertRaises(ValueError):
                    http_transport.read_response_body(result)
            result.close.assert_called_once()

    def test_exact_size_limit_is_accepted_and_closed(self):
        result = self.stream([b"a" * 8, b"b" * 8])
        with patch.object(http_transport, "MAX_RESPONSE_BYTES", 16):
            self.assertEqual(http_transport.read_response_body(result), b"a" * 8 + b"b" * 8)
        result.close.assert_called_once()

    def test_malformed_json_and_headers_never_echo_upstream_content(self):
        for body, headers in [
            (b"private-provider-secret", {}),
            (b"{}", {"Content-Length": "private-provider-secret"}),
            (b"\xff", {}),
            (b"{}", {"Content-Length": "-1"}),
            (b"[" * 2000 + b"]" * 2000, {}),
        ]:
            result = self.stream([body], headers)
            with self.assertRaises(ValueError) as caught:
                http_transport.read_response_json(result)
            self.assertNotIn("private-provider-secret", str(caught.exception))
            result.close.assert_called_once()

    def test_midstream_network_failure_always_closes_connection(self):
        def broken_stream():
            yield b"{"
            raise requests.ConnectionError("private-provider-secret")

        result = self.stream([])
        result.iter_content.return_value = broken_stream()
        with self.assertRaises(requests.ConnectionError):
            http_transport.read_response_body(result)
        result.close.assert_called_once()


class ProviderBoundaryTests(unittest.TestCase):
    def test_linkedin_redirect_cannot_forward_the_custom_api_key(self):
        redirected = response(status=302, body="private-provider-secret")
        redirected.headers["Location"] = "http://127.0.0.1/private"
        with patch.object(linkedin_service.requests, "get", return_value=redirected) as get:
            result = linkedin_service._request(
                "/profile/full", {"urn": "sample"}, retry_transient=False
            )
        self.assertFalse(result["ok"])
        get.assert_called_once()
        self.assertFalse(get.call_args.kwargs["allow_redirects"])
        self.assertTrue(get.call_args.kwargs["stream"])
        self.assertNotIn("private-provider-secret", json.dumps(result))

    def test_all_profile_connectors_reject_redirects(self):
        for module, callback, identifier in [
            (github_service, github_service.get_github_data, "someone"),
            (orcid_service, orcid_service.get_orcid_data, "0000-0000-0000-000X"),
        ]:
            with self.subTest(provider=module.__name__):
                redirected = response(status=307, body="private-provider-secret")
                with patch.object(module.requests, "get", return_value=redirected) as get:
                    result = callback(identifier)
                self.assertIn("erro", result)
                get.assert_called_once()
                self.assertFalse(get.call_args.kwargs["allow_redirects"])
                self.assertTrue(get.call_args.kwargs["stream"])
                self.assertNotIn("private-provider-secret", json.dumps(result))

    def test_linkedin_balance_redirect_does_not_expose_account_details(self):
        with patch.object(
            linkedin_service.requests, "get", return_value=response(status=302)
        ) as get:
            result = linkedin_service._credit_balance()
        self.assertFalse(result["ok"])
        self.assertFalse(get.call_args.kwargs["allow_redirects"])

    def test_credit_balance_returns_only_numeric_balance(self):
        payload = {
            "data": {
                "balance": 12,
                "key": "private-provider-secret",
                "email": "private@example.org",
            }
        }
        with patch.object(linkedin_service.requests, "get", return_value=response(payload)):
            self.assertEqual(linkedin_service._credit_balance(), {"ok": True, "balance": 12})

    def test_provider_failure_content_is_not_persisted_in_source_summary(self):
        failure = {"success": False, "message": "private-provider-secret at C:/internal/path"}
        with (
            patch.object(linkedin_service.requests, "get", return_value=response(failure)),
            patch.object(
                linkedin_service,
                "settings",
                replace(linkedin_service.settings, linkdapi_key="fake-key"),
            ),
        ):
            result = discovery_service.collect_configured_sources(STUDENT)
        rendered = json.dumps(result)
        self.assertNotIn("private-provider-secret", rendered)
        self.assertNotIn("C:/internal/path", rendered)
        self.assertFalse(result["sources"])

    def test_connection_errors_never_disclose_request_credentials(self):
        for module, callback, identifier in [
            (github_service, github_service.get_github_data, "someone"),
            (orcid_service, orcid_service.get_orcid_data, "0000-0000-0000-000X"),
            (
                linkedin_service,
                lambda value: linkedin_service._request(
                    "/profile/full", {"urn": value}, retry_transient=False
                ),
                "sample",
            ),
        ]:
            with self.subTest(provider=module.__name__):
                with patch.object(
                    module.requests,
                    "get",
                    side_effect=requests.ConnectionError("private-provider-secret"),
                ):
                    result = callback(identifier)
                self.assertNotIn("private-provider-secret", json.dumps(result))
                self.assertIn("erro", result)

    def test_github_rejects_api_path_and_query_injection(self):
        for identifier in [
            "../orgs",
            "https://github.com/../orgs",
            "user/repos",
            "user#fragment",
            "https://github.com/%2e%2e",
        ]:
            with self.subTest(identifier=identifier):
                with patch.object(github_service.requests, "get") as get:
                    result = github_service.get_github_data(identifier)
                self.assertIn("erro", result)
                get.assert_not_called()

    def test_valid_github_profile_and_malformed_repo_entries_are_safe(self):
        with patch.object(
            github_service.requests,
            "get",
            side_effect=[
                response({"name": "Pessoa Teste"}),
                response(
                    [
                        None,
                        "invalid",
                        {"name": "Projeto", "html_url": "https://github.com/person/project"},
                    ]
                ),
            ],
        ) as get:
            result = github_service.get_github_data("person")
        self.assertEqual(result["nome"], "Pessoa Teste")
        self.assertEqual([item["nome"] for item in result["projetos_recentes"]], ["Projeto"])
        self.assertTrue(all(call.kwargs["allow_redirects"] is False for call in get.call_args_list))

    def test_agent_streams_and_validates_response_without_network_access(self):
        config = replace(
            agent_service.settings,
            iflow_webhook_url="https://example.invalid/hook",
            iflow_api_key="fake-key",
            iflow_secret="fake-secret",
            iflow_application_name="Trajetto",
            iflow_provider="chatgpt",
        )
        with (
            patch.object(agent_service, "settings", config),
            patch.object(
                agent_service.requests, "post", return_value=response({"resposta": ANALYSIS})
            ) as post,
        ):
            self.assertEqual(
                agent_service.analyze_with_agent(STUDENT, SOURCES)["nome"], ANALYSIS["nome"]
            )
        self.assertTrue(post.call_args.kwargs["stream"])
        self.assertFalse(post.call_args.kwargs["allow_redirects"])


class LattesIntegrityTests(unittest.TestCase):
    def test_wrong_profile_cannot_be_used_as_fallback_or_match_by_filename(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            (output / "1234567890123456.json").write_text(
                json.dumps(
                    {
                        "informacoes_pessoais": {
                            "id_lattes": "9999999999999999",
                            "mention": "1234567890123456",
                        }
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaises(lattes_service.LattesIntegrationError):
                lattes_service._load_generated_json(output, "1234567890123456")

    def test_matching_structured_profile_is_accepted(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            expected = {"informacoes_pessoais": {"id_lattes": "1234567890123456"}}
            (output / "profile.json").write_text(json.dumps(expected), encoding="utf-8")
            self.assertEqual(
                lattes_service._load_generated_json(output, "1234567890123456")[0], expected
            )

    def test_malformed_and_oversized_artifacts_are_rejected(self):
        for body in ["[]", "null", "not-json", "x" * 100]:
            with self.subTest(body=body[:8]), tempfile.TemporaryDirectory() as directory:
                output = Path(directory)
                (output / "profile.json").write_text(body, encoding="utf-8")
                with patch.object(lattes_service, "MAX_LATTES_JSON_BYTES", 50):
                    with self.assertRaises(lattes_service.LattesIntegrationError):
                        lattes_service._load_generated_json(output, "1234567890123456")

    def test_line_injection_and_path_traversal_never_launch_the_subprocess(self):
        for identifier, name in [
            ("../../other", "Pessoa"),
            ("1234567890123456", "Pessoa\n9999999999999999, Outra"),
            ("1234567890123456", "Pessoa\x00"),
        ]:
            with patch.object(lattes_service.subprocess, "run") as run:
                with self.assertRaises(lattes_service.LattesIntegrationError):
                    lattes_service.run_script_lattes(identifier, name)
                run.assert_not_called()

    def test_name_cannot_inject_period_or_comment_into_the_list(self):
        observed = []

        def execute(arguments, **kwargs):
            run_dir = Path(arguments[2]).parent
            observed.append((run_dir / "pesquisador.list").read_text(encoding="utf-8"))
            self.assertIs(kwargs["stdout"], lattes_service.subprocess.DEVNULL)
            return SimpleNamespace(returncode=0)

        with (
            patch.dict(os.environ, {}, clear=False),
            patch.object(lattes_service.subprocess, "run", side_effect=execute),
            patch.object(
                lattes_service, "_load_generated_json", return_value=({}, Path("profile.json"))
            ),
        ):
            os.environ.pop("SCRIPTLATTES_DIR", None)
            os.environ.pop("SCRIPTLATTES_TEMPLATE", None)
            lattes_service.run_script_lattes("1234567890123456", "Pessoa,2020-2024#comment")
        self.assertEqual(len(observed[0].splitlines()), 1)
        self.assertEqual(observed[0].count(","), 1)
        self.assertNotIn("#", observed[0])

    def test_lattes_os_errors_do_not_expose_local_paths_or_process_logs(self):
        with patch.object(
            lattes_service,
            "run_script_lattes",
            side_effect=OSError("private-provider-secret at C:/internal/path"),
        ):
            result = lattes_service.get_lattes_data("Pessoa Teste", "1234567890123456")
        self.assertFalse(result["encontrado"])
        self.assertNotIn("private-provider-secret", json.dumps(result))
        self.assertNotIn("C:/internal/path", json.dumps(result))


if __name__ == "__main__":
    unittest.main()
