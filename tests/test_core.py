import copy
import os
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fixtures import ANALYSIS, SOURCES, STUDENT, authenticated_client

from backend.analysis import build_analysis_prompt, enrich_career_analysis, validate_analysis
from backend.repositories import aluno_repository as repository_module
from backend.services import aluno_service, discovery_service, lattes_service
from config import BASE_DIR, settings


class AnalysisTests(unittest.TestCase):
    def test_profile_text_cannot_expand_template_variables(self):
        student = {**STUDENT, "name": "$schema {name} Pessoa Teste"}
        sources = {"LinkedIn": {"texto": "$name $schema conteúdo original"}}
        prompt = build_analysis_prompt(student, sources)
        self.assertIn("$schema {name} Pessoa Teste", prompt)
        self.assertIn("$name $schema conteúdo original", prompt)
        self.assertIn('"historico_profissional"', prompt)

    def test_unknown_first_job_year_is_derived_for_saved_reports(self):
        for year in [0, "0", None, ""]:
            with self.subTest(year=year):
                result = enrich_career_analysis({**ANALYSIS, "ano_primeiro_emprego": year}, STUDENT)
                self.assertEqual(result["ano_primeiro_emprego_calculado"], 2023)

    def test_categories_and_insertion_follow_the_same_domain_rules(self):
        for year, expected in [
            (2021, "Antes ou durante a graduação"),
            (2022, "No ano de formação"),
            (2023, "Até 1 ano após a formação"),
            (2025, "Mais de 1 ano após a formação"),
        ]:
            with self.subTest(year=year):
                result = enrich_career_analysis(
                    {
                        **ANALYSIS,
                        "ano_primeiro_emprego": year,
                        "tipo_organizacao_atual": "valor inválido",
                    },
                    STUDENT,
                )
                self.assertEqual(result["momento_insercao_profissional"], expected)
                self.assertEqual(result["tipo_organizacao_atual"], "Não identificada")

    def test_validation_normalizes_without_mutating_the_received_data(self):
        original = copy.deepcopy(ANALYSIS)
        original["certificacoes"] = ["Curso A", "Curso A", ""]
        validated = validate_analysis(original)
        self.assertEqual(validated["certificacoes"], ["Curso A"])
        self.assertIsNone(validated["ano_primeiro_emprego"])
        self.assertEqual(original["ano_primeiro_emprego"], 0)
        self.assertEqual(len(original["certificacoes"]), 3)


class CollectionTests(unittest.TestCase):
    def test_collects_only_requested_sources_and_preserves_their_names(self):
        student = {
            **STUDENT,
            "network_urls": {
                "LinkedIn": "https://example.org/perfil",
                "Lattes": "http://lattes.cnpq.br/1234567890123456",
                "GitHub": "https://github.com/teste",
                "Site pessoal": "https://example.org",
            },
        }
        with (
            patch.object(
                discovery_service, "get_linkedin_data", return_value=SOURCES["LinkedIn"]
            ) as linkedin,
            patch.object(
                discovery_service,
                "get_lattes_data",
                return_value={"encontrado": True, "dados": SOURCES["Lattes"]},
            ) as lattes,
            patch.object(
                discovery_service, "get_github_data", return_value={"repositorios": []}
            ) as github,
            patch.object(discovery_service, "get_orcid_data") as orcid,
        ):
            result = discovery_service.collect_configured_sources(student)
        linkedin.assert_called_once_with(student["network_urls"]["LinkedIn"])
        github.assert_called_once_with(student["network_urls"]["GitHub"])
        lattes.assert_called_once()
        orcid.assert_not_called()
        self.assertEqual(list(result["sources"]), ["LinkedIn", "Lattes", "GitHub"])
        self.assertEqual(
            result["source_summary"]["Site pessoal"]["status"], "registrada_sem_conector"
        )

    def test_connector_failure_does_not_discard_other_sources(self):
        student = {**STUDENT, "network_urls": {"LinkedIn": "teste", "GitHub": "teste"}}
        with (
            patch.object(
                discovery_service, "get_linkedin_data", side_effect=RuntimeError("falha simulada")
            ),
            patch.object(discovery_service, "get_github_data", return_value={"nome": "Teste"}),
        ):
            result = discovery_service.collect_configured_sources(student)
        self.assertNotIn("LinkedIn", result["sources"])
        self.assertIn("GitHub", result["sources"])
        self.assertEqual(result["source_summary"]["LinkedIn"]["status"], "erro_interno")

    def test_lattes_uses_the_integration_in_this_project_and_cleans_temporary_files(self):
        with patch.dict(os.environ):
            os.environ.pop("SCRIPTLATTES_DIR", None)
            os.environ.pop("SCRIPTLATTES_TEMPLATE", None)
            with (
                patch.object(
                    lattes_service.subprocess,
                    "run",
                    return_value=SimpleNamespace(returncode=0, stdout="", stderr=""),
                ) as run,
                patch.object(
                    lattes_service,
                    "_load_generated_json",
                    return_value=({"nome": "Pessoa Teste"}, Path("teste.json")),
                ),
            ):
                result = lattes_service.run_script_lattes("1234567890123456", "Pessoa Teste")
        arguments = run.call_args.args[0]
        self.assertEqual(Path(arguments[1]), BASE_DIR / "integrations/scriptLattes/scriptLattes.py")
        self.assertFalse(Path(arguments[2]).exists())
        self.assertEqual(result["raw_data"]["nome"], "Pessoa Teste")


class StorageAndApiTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.config = replace(settings, supabase_url="", supabase_key="")
        self.config_patch = patch.object(repository_module, "settings", self.config)
        self.config_patch.start()
        self.addCleanup(self.config_patch.stop)
        self.repository = repository_module.AlunoRepository(
            Path(self.directory.name) / "alunos.json"
        )
        self.record = {
            "student_name": STUDENT["name"],
            "course": STUDENT["course"],
            "graduation_year": "2022",
            "extracted_content": copy.deepcopy(ANALYSIS),
            "raw_data": copy.deepcopy(SOURCES),
        }

    def test_local_upsert_preserves_identity_and_all_collected_data(self):
        first = self.repository.upsert_by_name(self.record)
        second = self.repository.upsert_by_name(
            {**self.record, "id": first["id"], "student_email": "teste@example.org"}
        )
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(first["saved_at"], second["saved_at"])
        self.assertEqual(len(self.repository.list_all()), 1)
        self.assertEqual(self.repository.get_by_id(first["id"])["raw_data"], SOURCES)

    def test_remote_failure_preserves_the_report_locally(self):
        remote_config = replace(
            self.config, supabase_url="https://example.invalid", supabase_key="fake"
        )
        with (
            patch.object(repository_module, "settings", remote_config),
            patch.object(
                repository_module, "get_supabase_client", side_effect=RuntimeError("falha simulada")
            ),
            self.assertLogs(repository_module.logger, level="WARNING"),
        ):
            saved = self.repository.upsert_by_name(self.record)
        self.assertEqual(saved["storage_status"], "local-fallback")
        self.assertEqual(self.repository.get_by_id(saved["id"])["extracted_content"], ANALYSIS)

    def test_save_list_reports_and_pdf_routes(self):
        client = authenticated_client(self)
        with patch.object(aluno_service, "aluno_repository", self.repository):
            saved = client.post("/api/save", json=self.record)
            self.assertEqual(saved.status_code, 200)
            record_id = saved.get_json()["student"]["id"]
            self.assertEqual(client.get("/api/students").get_json()["total"], 1)
            self.assertEqual(client.get("/api/relatorio").get_json()["total_egressos"], 1)
            for url in [f"/api/students/{record_id}/pdf", "/api/relatorio/pdf"]:
                with self.subTest(url=url):
                    pdf = client.get(url)
                    self.assertEqual(pdf.status_code, 200)
                    self.assertEqual(pdf.mimetype, "application/pdf")
                    self.assertTrue(pdf.data.startswith(b"%PDF"))
            pdf = client.post("/api/relatorio/egresso/pdf", json=self.record)
            self.assertTrue(pdf.data.startswith(b"%PDF"))
            self.assertEqual(client.delete(f"/api/students/{record_id}").status_code, 200)
            self.assertEqual(self.repository.list_all(), [])

    def test_factory_serves_compiled_page_and_assets_from_the_project_root(self):
        client = authenticated_client(self)
        with client.get("/") as response:
            self.assertEqual(response.status_code, 200)
            self.assertIn(b"react/assets/app.js", response.data)
        with client.get("/static/react/assets/app.js") as asset:
            self.assertEqual(asset.status_code, 200)


if __name__ == "__main__":
    unittest.main()
