import copy
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fixtures import ANALYSIS, SOURCES, STUDENT, authenticated_client, response

from backend.repositories import aluno_repository as repository
from backend.services import aluno_service, analysis_service, discovery_service, lattes_service
from backend.services import linkedin_service as linkedin
from config import settings


class SourcePreservationTests(unittest.TestCase):
    def test_large_curriculum_flows_from_collector_to_save_reopen_and_pdf(self):
        jobs = {}
        client = authenticated_client(self)
        access = client.application.extensions["access_store"]
        owner = access.user(client.get("/api/auth/session").get_json()["user"]["id"])
        lattes = {
            "informacoes_pessoais": {"id_lattes": "1234567890123456"},
            "atuacao_profissional": [{"cargo": f"Cargo {i}"} for i in range(19)],
            "producao_bibliografica": {"artigos": [{"titulo": f"Artigo {i}"} for i in range(12)]},
            # A seção não faz parte do prompt e torna o original maior que o limite do POST do PDF.
            "bancas": {"bancas_detalhadas": ["D" * (1024 * 1024 + 1)]},
        }
        linked = {**SOURCES["LinkedIn"], "outro_campo": {"lista": ["detalhe"]}}
        student = {
            **STUDENT,
            "network_urls": {**STUDENT["network_urls"], "Lattes": "1234567890123456"},
        }
        with (
            patch.object(lattes_service, "run_script_lattes", return_value={"raw_data": lattes}),
            patch.object(discovery_service, "get_linkedin_data", return_value=linked),
            patch.object(analysis_service, "ensure_agent_configured"),
            patch.object(analysis_service, "suggest_organization_type", return_value=None),
            patch.object(
                analysis_service, "analyze_with_agent", return_value=copy.deepcopy(ANALYSIS)
            ) as agent,
        ):
            jobs[owner["id"]] = {"status": "completed", **analysis_service.run_analysis(student)}
        sent = agent.call_args.args[1]
        self.assertEqual(sent["LinkedIn"], linked)
        self.assertEqual(sent["Lattes"]["atuacao_profissional"], lattes["atuacao_profissional"])
        self.assertNotIn("bancas", sent["Lattes"])
        self.assertEqual(jobs[owner["id"]]["raw_data"]["Lattes"], lattes)

        with (
            tempfile.TemporaryDirectory() as directory,
            patch.object(
                repository, "settings", replace(settings, supabase_url="", supabase_key="")
            ),
            patch(
                "backend.routes.get_status", side_effect=lambda _, owner_id: jobs.get(owner_id, {})
            ),
        ):
            db = repository.AlunoRepository(Path(directory) / "students.json")
            with patch.object(aluno_service, "aluno_repository", db):
                saved = client.post(
                    "/api/save", json={"analysis_id": "completed", "raw_data": {"fabricated": True}}
                )
                self.assertEqual(saved.status_code, 200, saved.get_json().get("message"))
                record_id = saved.get_json()["student"]["id"]
                reopened = client.get(f"/api/students/{record_id}").get_json()["student"]
                self.assertEqual(reopened["raw_data"], jobs[owner["id"]]["raw_data"])
                pdf = client.post("/api/relatorio/egresso/pdf", json={"analysis_id": "completed"})
                self.assertEqual(pdf.status_code, 200)
                self.assertTrue(pdf.data.startswith(b"%PDF-"))
                other = access.save_user(
                    owner,
                    {"name": "Outra pessoa", "email": "other@example.org", "role_id": "analyst"},
                )
                with client.session_transaction() as session:
                    session["access_token"] = access.create_session(other["id"], 1)
                for path in ("/api/save", "/api/relatorio/egresso/pdf"):
                    self.assertEqual(
                        client.post(path, json={"analysis_id": "completed"}).status_code, 404
                    )

    def test_shared_record_only_reuses_local_sources_for_the_same_report_version(self):
        profile = {"LinkedIn": SOURCES["LinkedIn"]}
        shared = {"id": 17, "extracted_content": {"cargo_atual": "Cargo"}, "network_urls": {}}
        local = {
            **shared,
            "id": "local-id",
            "remote_id": 17,
            "storage_status": "supabase",
            "raw_data": profile,
        }
        remote = MagicMock()
        query = remote.table().select().eq().execute
        configured = replace(settings, supabase_url="https://example.invalid", supabase_key="fake")
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.object(repository, "settings", configured),
            patch.object(repository, "get_supabase_client", return_value=remote),
        ):
            db = repository.AlunoRepository(Path(directory) / "students.json")
            db._write_local([local])
            query.return_value = SimpleNamespace(data=[shared])
            self.assertEqual(db.get_by_id("17")["raw_data"], profile)
            query.return_value = SimpleNamespace(
                data=[{**shared, "extracted_content": {"cargo_atual": "Novo"}}]
            )
            self.assertNotIn("raw_data", db.get_by_id("17"))
            query.return_value = SimpleNamespace(
                data=[{**shared, "raw_data": {"Lattes": {"original": True}}}]
            )
            self.assertEqual(db.get_by_id("17")["raw_data"], {"Lattes": {"original": True}})

    def test_sync_with_source_storage_enabled_requires_confirmation_of_raw_data(self):
        raw = {"Lattes": {"atuacao_profissional": [{"cargo": "Exemplo"}]}}
        remote = MagicMock()
        insert = remote.table().insert()
        configured = replace(
            settings,
            supabase_url="https://example.invalid",
            supabase_key="fake",
            supabase_store_raw_data=True,
        )
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.object(repository, "settings", configured),
            patch.object(repository, "get_supabase_client", return_value=remote),
        ):
            db = repository.AlunoRepository(Path(directory) / "students.json")
            insert.execute.return_value = SimpleNamespace(data=[{"id": 8}])
            with self.assertLogs(repository.logger, level="WARNING"):
                saved = db.upsert_by_name({"student_name": "Pessoa Teste", "raw_data": raw})
            self.assertEqual(saved["storage_status"], "local-fallback")
            self.assertEqual(saved["remote_id"], 8)
            self.assertEqual(db._read_local()[0]["raw_data"], raw)
            self.assertEqual(remote.table().insert.call_args.args[0]["raw_data"], raw)

    def test_certification_endpoint_accepts_wrapped_lists_and_distinguishes_empty_from_failure(
        self,
    ):
        for items in ([], [{"name": "Certificação", "provider_field": {"issuer": "Organização"}}]):
            with (
                self.subTest(items=items),
                patch.object(
                    linkedin.requests,
                    "get",
                    return_value=response({"success": True, "data": items}),
                ),
            ):
                profile = linkedin._complete_certifications({}, "urn:li:profile:example")
                self.assertEqual(profile["certifications"], items)
                self.assertEqual(
                    profile["_trajetto_integracao"]["certificacoes"]["quantidade"], len(items)
                )


if __name__ == "__main__":
    unittest.main()
