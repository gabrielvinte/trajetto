import copy
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fixtures import ANALYSIS, STUDENT, authenticated_client

from backend.auth import AccessError
from backend.jobs import analysis_worker as jobs
from backend.repositories import aluno_repository as repository_module
from backend.services import aluno_service
from backend.validation import validate_analysis_input, validate_saved_record
from config import settings


class SavedRecordValidationTests(unittest.TestCase):
    def setUp(self):
        self.record = {
            "student_name": "Pessoa Teste",
            "course": "Sistemas de Informação",
            "graduation_year": "2022",
            "network_urls": {"LinkedIn": "https://www.linkedin.com/in/pessoa-teste"},
            "extracted_content": copy.deepcopy(ANALYSIS),
        }

    def test_malformed_records_do_not_reach_persistence(self):
        attempts = [
            {"id": {"$ne": ""}},
            {"remote_id": ["another-id"]},
            {"remote_id": "1).or(id.gt.0"},
            {"id": True},
            {"graduation_year": {"year": 2022}},
            {"graduation_year": True},
            {"graduation_year": "2022\nInjected"},
            {"networks": "LinkedIn"},
            {"networks": [None]},
            {"networks": ["x"] * 11},
            {"student_name": "Pessoa\r\nInjected"},
            {"network_urls": {"Site": "javascript:alert(1)"}},
            {"network_urls": {"Site": "data:text/html,payload"}},
            {"network_urls": {"Site": []}},
            {"network_urls": {"GitHub": "https://github.com.evil.example/user"}},
            {"network_urls": {" GitHub ": "https://evil.example/user"}},
            {"extracted_content": {"cargo_atual": {"unexpected": "object"}}},
            {"extracted_content": {"historico_profissional": "not-an-array"}},
            {"extracted_content": {"historico_profissional": [None]}},
            {"extracted_content": {"historico_profissional": [{"cargo": []}]}},
            {"extracted_content": {"certificacoes": [{"name": "unexpected-object"}]}},
            {"extracted_content": {"cursos_complementares": [None]}},
        ]
        with patch.object(aluno_service, "aluno_repository") as repository:
            for attempt in attempts:
                with self.subTest(attempt=attempt), self.assertRaises(ValueError):
                    aluno_service.save_egresso({**self.record, **attempt})
            repository.upsert_by_name.assert_not_called()

    def test_api_rejects_invalid_record_without_modifying_storage(self):
        client = authenticated_client(self)
        with patch.object(aluno_service, "aluno_repository") as repository:
            for attempt in [
                {"remote_id": {"$gt": 0}},
                {"network_urls": {"Site pessoal": "javascript:alert(document.cookie)"}},
                {"extracted_content": {"historico_profissional": ["invalid"]}},
            ]:
                with self.subTest(attempt=attempt):
                    response = client.post("/api/save", json={**self.record, **attempt})
                    self.assertEqual(response.status_code, 400)
                    self.assertNotIn("Traceback", response.get_data(as_text=True))
            repository.upsert_by_name.assert_not_called()

    def test_legacy_optional_fields_and_complete_evidence_are_preserved(self):
        original = {
            **self.record,
            "id": "local-uuid",
            "remote_id": 17,
            "graduation_year": 2022,
            "raw_data": {"LinkedIn": {"courses": [{"name": "Curso complementar"}]}},
            "extracted_content": {
                **ANALYSIS,
                "ano_primeiro_emprego": None,
                "historico_profissional": [{"cargo": "Desenvolvedor"}],
                "cursos_complementares": ["Curso complementar"],
                "campo_legado": {"evidencia": "Texto preservado"},
            },
        }
        before = copy.deepcopy(original)
        validate_saved_record(original)
        with patch.object(aluno_service, "aluno_repository") as repository:
            repository.upsert_by_name.side_effect = lambda record: record
            saved = aluno_service.save_egresso(original)
        self.assertEqual(original, before)
        self.assertEqual(saved["raw_data"], original["raw_data"])
        self.assertEqual(
            saved["extracted_content"]["cursos_complementares"], ["Curso complementar"]
        )
        self.assertEqual(
            saved["extracted_content"]["campo_legado"],
            original["extracted_content"]["campo_legado"],
        )

    def test_source_alias_whitespace_cannot_bypass_official_domain_validation(self):
        with self.assertRaises(AccessError):
            validate_analysis_input(
                {"network_urls": {" LinkedIn ": "https://evil.example/in/person"}}
            )
        validate_analysis_input({"linkedin_url": "https://www.linkedin.com/in/jos%C3%A9-exemplo"})


class RepositoryIntegrityTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "students.json"
        self.local_settings = replace(settings, supabase_url="", supabase_key="")
        self.remote_settings = replace(
            settings, supabase_url="https://example.invalid", supabase_key="fake"
        )
        self.settings_patch = patch.object(repository_module, "settings", self.local_settings)
        self.settings_patch.start()
        self.addCleanup(self.settings_patch.stop)
        self.repository = repository_module.AlunoRepository(self.path)
        self.record = {
            "id": "local-id",
            "remote_id": 17,
            "student_name": "Pessoa Teste",
            "storage_status": "supabase",
            "extracted_content": copy.deepcopy(ANALYSIS),
        }
        self.repository._write_local([self.record])

    def test_mismatched_identities_are_rejected_before_any_write(self):
        before = self.path.read_bytes()
        with patch.object(self.repository, "_upsert_supabase") as remote:
            for record in [
                {**self.record, "remote_id": 18},
                {**self.record, "id": "other-local-id"},
            ]:
                with self.subTest(record=record), self.assertRaises(ValueError):
                    self.repository.upsert_by_name(record)
            remote.assert_not_called()
        self.assertEqual(self.path.read_bytes(), before)

    def test_parallel_remote_saves_are_serialized_across_repository_instances(self):
        other = repository_module.AlunoRepository(self.path)
        first_entered = threading.Event()
        second_entered = threading.Event()
        release_first = threading.Event()
        remote_versions = []

        def synchronize(repository, record):
            if record["student_name"] == "First version":
                first_entered.set()
                if not release_first.wait(5):
                    raise RuntimeError("test synchronization timed out")
            else:
                second_entered.set()
            remote_versions.append(record["student_name"])
            return {**record, "id": 17}

        with (
            patch.object(repository_module, "settings", self.remote_settings),
            patch.object(repository_module.AlunoRepository, "_upsert_supabase", synchronize),
            ThreadPoolExecutor(max_workers=2) as pool,
        ):
            first = pool.submit(
                self.repository.upsert_by_name, {**self.record, "student_name": "First version"}
            )
            self.assertTrue(first_entered.wait(5))
            second = pool.submit(
                other.upsert_by_name, {**self.record, "student_name": "Second version"}
            )
            try:
                self.assertFalse(second_entered.wait(0.15))
            finally:
                release_first.set()
            first.result(timeout=5)
            second.result(timeout=5)
        self.assertEqual(remote_versions, ["First version", "Second version"])
        rows = self.repository._read_local()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["student_name"], remote_versions[-1])

    def test_delete_waits_for_sync_and_cannot_resurrect_a_record(self):
        other = repository_module.AlunoRepository(self.path)
        syncing = threading.Event()
        release_sync = threading.Event()
        deleted = threading.Event()
        remote = MagicMock()
        remote.table().delete().eq().execute.side_effect = lambda: (
            deleted.set() or SimpleNamespace(data=[{"id": 17}])
        )

        def synchronize(record):
            syncing.set()
            if not release_sync.wait(5):
                raise RuntimeError("test synchronization timed out")
            return {**record, "id": 17}

        with (
            patch.object(repository_module, "settings", self.remote_settings),
            patch.object(repository_module, "get_supabase_client", return_value=remote),
            patch.object(self.repository, "_upsert_supabase", side_effect=synchronize),
            ThreadPoolExecutor(max_workers=2) as pool,
        ):
            saving = pool.submit(self.repository.upsert_by_name, self.record)
            self.assertTrue(syncing.wait(5))
            deleting = pool.submit(other.delete, "local-id")
            try:
                self.assertFalse(deleted.wait(0.15))
            finally:
                release_sync.set()
            saving.result(timeout=5)
            self.assertTrue(deleting.result(timeout=5))
        self.assertEqual(self.repository._read_local(), [])

    def test_corrupt_local_structure_is_not_silently_overwritten(self):
        self.path.write_text('[{"id": "one"}, null]', encoding="utf-8")
        before = self.path.read_bytes()
        with (
            self.assertLogs(repository_module.logger, level="ERROR"),
            self.assertRaises(RuntimeError),
        ):
            self.repository.upsert_by_name(self.record)
        self.assertEqual(self.path.read_bytes(), before)

    def test_remote_fallback_can_resolve_the_same_remote_identity(self):
        found = self.repository.get_by_id("17")
        self.assertEqual(found["id"], "local-id")

    def test_sync_errors_do_not_log_provider_secrets_or_return_them(self):
        with (
            patch.object(repository_module, "settings", self.remote_settings),
            patch.object(
                self.repository,
                "_upsert_supabase",
                side_effect=RuntimeError("token=secret-sentinel"),
            ),
            self.assertLogs(repository_module.logger, level="WARNING") as logs,
        ):
            saved = self.repository.upsert_by_name(self.record)
        self.assertNotIn("secret-sentinel", str(saved))
        self.assertNotIn("secret-sentinel", "\n".join(logs.output))
        self.assertEqual(saved["storage_status"], "local-fallback")

    def test_missing_insert_confirmation_remains_pending_locally(self):
        remote = MagicMock()
        remote.table().insert().execute.return_value = SimpleNamespace(data=[])
        new_record = {"student_name": "Outro egresso", "extracted_content": copy.deepcopy(ANALYSIS)}
        with (
            patch.object(repository_module, "settings", self.remote_settings),
            patch.object(repository_module, "get_supabase_client", return_value=remote),
            self.assertLogs(repository_module.logger, level="WARNING"),
        ):
            saved = self.repository.upsert_by_name(new_record)
        self.assertEqual(saved["storage_status"], "local-fallback")
        self.assertIsNone(saved.get("remote_id"))
        self.assertEqual(saved["extracted_content"], new_record["extracted_content"])
        self.assertEqual(len(self.repository._read_local()), 2)

    def test_denied_update_is_not_confirmed_by_a_stale_readable_row(self):
        remote = MagicMock()
        remote.table().select().eq().execute.return_value = SimpleNamespace(data=[{"id": 17}])
        remote.table().update().eq().execute.return_value = SimpleNamespace(data=[])
        with (
            patch.object(repository_module, "settings", self.remote_settings),
            patch.object(repository_module, "get_supabase_client", return_value=remote),
            self.assertLogs(repository_module.logger, level="WARNING"),
        ):
            saved = self.repository.upsert_by_name(
                {**self.record, "student_name": "Nome atualizado"}
            )
        self.assertEqual(saved["storage_status"], "local-fallback")
        self.assertEqual(saved["student_name"], "Nome atualizado")
        self.assertEqual(saved["remote_id"], 17)

    def test_unconfirmed_remote_delete_preserves_local_record(self):
        remote = MagicMock()
        remote.table().delete().eq().execute.return_value = SimpleNamespace(data=[])
        before = self.path.read_bytes()
        with (
            patch.object(repository_module, "settings", self.remote_settings),
            patch.object(repository_module, "get_supabase_client", return_value=remote),
            self.assertLogs(repository_module.logger, level="ERROR"),
            self.assertRaises(RuntimeError),
        ):
            self.repository.delete("local-id")
        self.assertEqual(self.path.read_bytes(), before)


class WorkerIntegrityTests(unittest.TestCase):
    def test_caller_cannot_modify_an_already_queued_profile(self):
        student = copy.deepcopy(STUDENT)
        with (
            patch.object(jobs, "_statuses", {}),
            patch.object(jobs, "_latest_by_user", {}),
            patch.object(jobs, "_owners", {}),
            patch.object(jobs, "_deadlines", {}),
            patch.object(jobs.threading, "Thread") as thread,
        ):
            identifier = jobs.create_analysis(student, "owner")
            student["network_urls"]["LinkedIn"] = "https://evil.example/profile"
            status = jobs.get_status(identifier, "owner")
            self.assertEqual(status["student_data"], STUDENT)
            self.assertEqual(thread.call_args.kwargs["args"][1], STUDENT)
            self.assertEqual(jobs.get_status(identifier, "another-user"), {})


if __name__ == "__main__":
    unittest.main()
