import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from backend.repositories import aluno_repository as repository_module
from backend.services import aluno_service, report_service
from backend.services.pdf_service import build_institutional_pdf
from config import settings

STATUSES = [
    "Vínculo profissional atual identificado",
    "Atuação autônoma/empreendedora identificada",
    "Desemprego informado",
    "Nenhum vínculo atual identificado",
    "Não identificada",
    None,
]


def record(index, *, course=None, status="Vínculo profissional atual identificado"):
    content = (
        {}
        if status is None
        else {
            "nome": f"Pessoa {index}",
            "situacao_profissional_atual": status,
            "cargo_atual": "Cargo antigo" if status == "Não identificada" else "Desenvolvedor",
            "empresa_atual": "Empresa",
            "area_atuacao": "Tecnologia",
            "classificacao_relacao_formacao": "Direta",
        }
    )
    return {
        "id": str(index),
        "student_name": f"Pessoa {index:05}",
        "course": course or ("Sistemas de Informação" if index % 2 else "Direito"),
        "graduation_year": str(2020 + index % 3),
        "saved_at": "2026-11-05T00:00:00Z",
        "extracted_content": content,
    }


class PaginationAndReportTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.config = replace(settings, supabase_url="", supabase_key="")
        self.settings_patch = patch.object(repository_module, "settings", self.config)
        self.settings_patch.start()
        self.addCleanup(self.settings_patch.stop)
        self.repository = repository_module.AlunoRepository(Path(directory.name) / "alunos.json")
        self.repo_patch = patch.object(aluno_service, "aluno_repository", self.repository)
        self.repo_patch.start()
        self.addCleanup(self.repo_patch.stop)

    def fill(self, records):
        self.repository._write_local(records)

    def test_five_thousand_records_are_paginated_before_delivery(self):
        self.fill([record(index) for index in range(5000)])
        first = aluno_service.list_egressos_page(page=1, page_size=25)
        last = aluno_service.list_egressos_page(page=200, page_size=25)
        self.assertEqual(first["total"], 5000)
        self.assertEqual(first["total_pages"], 200)
        self.assertEqual(len(first["students"]), 25)
        self.assertEqual(len(last["students"]), 25)
        self.assertTrue(
            {row["id"] for row in first["students"]}.isdisjoint(
                {row["id"] for row in last["students"]}
            )
        )
        report = report_service.build_report()
        self.assertEqual(report["total_egressos"], 5000)
        self.assertEqual(sum(course["total"] for course in report["by_course"]), 5000)
        self.assertEqual(report["tabela"], [])
        self.assertLess(len(json.dumps(report)), 12000)

    def test_filters_apply_to_all_records_and_reset_invalid_last_page(self):
        self.fill([record(index) for index in range(205)])
        page = aluno_service.list_egressos_page(
            page=99, page_size=10, course="Sistemas de Informação", year="2021"
        )
        expected = [
            row
            for row in self.repository.list_all()
            if row["course"] == "Sistemas de Informação" and row["graduation_year"] == "2021"
        ]
        self.assertEqual(page["total"], len(expected))
        self.assertEqual(page["page"], page["total_pages"])
        self.assertEqual(len(page["courses"]), 2)
        self.assertEqual(aluno_service.list_egressos_page(q="sistemas de informacao")["total"], 102)
        self.assertEqual(aluno_service.list_egressos_page(q="não existe")["students"], [])

    def test_list_returns_summary_and_detail_retains_complete_data(self):
        original = record(1)
        original["raw_data"] = {"dados": "Texto extenso" * 1000}
        original["extracted_content"]["historico_profissional"] = [
            {"descricao": "Texto extenso" * 1000}
        ]
        original["extracted_content"]["resumo_trajetoria"] = "Texto extenso" * 1000
        self.fill([original])
        listed = aluno_service.list_egressos_page()["students"][0]
        self.assertNotIn("raw_data", listed)
        self.assertNotIn("historico_profissional", listed["extracted_content"])
        self.assertNotIn("resumo_trajetoria", listed["extracted_content"])
        detail = aluno_service.get_egresso("1")
        self.assertEqual(detail["raw_data"], original["raw_data"])
        self.assertEqual(detail["extracted_content"]["curso_institucional"], original["course"])
        self.assertEqual(
            detail["extracted_content"]["ano_formacao_institucional"], original["graduation_year"]
        )

    def test_employment_never_uses_old_job_or_absence_as_unemployment(self):
        self.fill(
            [
                record(index, course="Direito", status=status)
                for index, status in enumerate(STATUSES)
            ]
        )
        report = report_service.build_report()
        self.assertEqual(
            report["employment"],
            {
                "employed": 2,
                "unemployed": 1,
                "unknown": 3,
            },
        )
        self.assertEqual(report["known_status_count"], 3)
        self.assertEqual(report["employment_rate"], 66.7)
        self.assertEqual(report["coverage_rate"], 50)
        self.assertEqual(sum(report["employment"].values()), report["total_egressos"])
        self.assertEqual(report["atuacao_profissional_identificada"], 2)
        unknown = aluno_service.list_egressos_page(employment="unknown")
        self.assertEqual(unknown["total"], 3)
        self.assertEqual(
            aluno_service.get_egresso("1")["extracted_content"]["situacao_profissional_atual"],
            "Atuação profissional identificada",
        )
        previous_job = next(row for row in unknown["students"] if row["id"] == "4")
        self.assertEqual(previous_job["extracted_content"]["cargo_atual"], "Cargo antigo")

    def test_academic_continuity_and_comparison_use_documented_current_data(self):
        active = record(1, course="Direito")
        active["extracted_content"].update(
            situacao_continuidade_academica="Identificada",
            continuidade_formativa="Especialização em Direito Digital, 2024.",
            atuacao_atual_relacao_formacao="Parcialmente relacionada",
        )
        unknown = record(2, course="Direito", status="Nenhum vínculo atual identificado")
        unknown["extracted_content"]["atuacao_atual_relacao_formacao"] = "Relacionada"
        self.fill([active, unknown])

        report = report_service.build_report(course="Direito")
        self.assertEqual(report["continuidade_academica_identificada"], 1)
        self.assertEqual(report["by_course"][0]["continuidade_academica_identificada"], 1)
        self.assertEqual(report["by_course"][0]["atuacao_relacionada_formacao"], 1)
        self.assertEqual(
            report["atuacao_atual_formacao"],
            [
                {"situacao": "Parcialmente relacionada", "count": 1},
                {"situacao": "Não identificada", "count": 1},
            ],
        )

    def test_course_year_filters_and_no_information_have_explicit_denominators(self):
        self.fill(
            [record(1, course="Medicina", status="Não identificada"), record(2, course="Direito")]
        )
        report = report_service.build_report(course="Medicina", year="2021")
        self.assertEqual(report["total_base"], 2)
        self.assertEqual(report["total_egressos"], 1)
        self.assertIsNone(report["employment_rate"])
        self.assertEqual(report["coverage_rate"], 0)
        self.assertEqual(len(report["by_course"]), 1)
        self.assertEqual(report["by_course"][0]["course"], "Medicina")
        empty = report_service.build_report(course="Curso inexistente")
        self.assertEqual(empty["total_egressos"], 0)
        self.assertIsNone(empty["employment_rate"])
        self.assertTrue(build_institutional_pdf(report)[0].startswith(b"%PDF"))

    def test_missing_professional_information_is_not_an_analysis_state(self):
        self.fill(
            [
                record(1, status=None),
                record(2, status="Não identificada"),
                record(3),
            ]
        )
        report = report_service.build_report()
        self.assertEqual(report["employment"]["unknown"], 2)
        self.assertNotIn("unanalysed", report["employment"])
        self.assertNotIn("unanalysed_count", report)
        self.assertNotIn("analyzed_count", report)
        self.assertEqual(report["known_status_count"], 1)
        self.assertEqual(report["employment_rate"], 100)
        self.assertEqual(report["coverage_rate"], 33.3)
        self.assertEqual(sum(report["employment"].values()), 3)
        self.assertEqual(sum(item["unknown"] for item in report["by_course"]), 2)
        unknown = aluno_service.list_egressos_page(employment="unknown")
        self.assertEqual(unknown["total"], 2)
        self.assertEqual({row["employment_status"] for row in unknown["students"]}, {"unknown"})
        self.assertEqual(aluno_service.get_egresso("1")["extracted_content"], {})

    def test_cache_is_invalidated_after_save(self):
        self.fill([record(1)])
        self.assertEqual(aluno_service.list_egressos_page()["total"], 1)
        self.repository.upsert_by_name(record(2))
        self.assertEqual(aluno_service.list_egressos_page()["total"], 2)

    def test_invalid_pagination_and_employment_are_rejected(self):
        for options in [
            {"page": 0},
            {"page_size": 0},
            {"page_size": 101},
            {"employment": "invalid"},
        ]:
            with self.subTest(options=options), self.assertRaises(ValueError):
                aluno_service.list_egressos_page(**options)

    def test_homonyms_without_stable_identifiers_are_not_merged(self):
        first = self.repository.upsert_by_name(record(1))
        same_name = {**record(2), "student_name": first["student_name"]}
        same_name.pop("id")
        second = self.repository.upsert_by_name(same_name)
        self.assertNotEqual(first["id"], second["id"])
        self.assertEqual(len(self.repository.list_all()), 2)

    def test_email_course_and_year_match_only_when_unique(self):
        initial = {**record(1), "student_email": "pessoa@example.org"}
        first = self.repository.upsert_by_name(initial)
        update = {**initial, "student_name": "Nome corrigido"}
        update.pop("id")
        second = self.repository.upsert_by_name(update)
        self.assertEqual(first["id"], second["id"])
        other_course = {**update, "course": "Outro curso"}
        third = self.repository.upsert_by_name(other_course)
        self.assertNotEqual(first["id"], third["id"])

    def test_parallel_local_saves_do_not_lose_records(self):
        with ThreadPoolExecutor(max_workers=5) as pool:
            list(pool.map(self.repository.upsert_by_name, [record(index) for index in range(25)]))
        self.assertEqual(len(self.repository.list_all()), 25)


class RemoteQuery:
    def __init__(self, rows, limit=500):
        self.rows = rows
        self.limit = limit
        self.calls = []
        self.columns = "*"

    def table(self, name):
        return self

    def select(self, columns, count=None):
        self.columns = columns
        self.count_requested = count
        return self

    def order(self, field, **options):
        return self

    def range(self, start, end):
        self.start = start
        self.end = end
        self.calls.append((start, end))
        return self

    def execute(self):
        return SimpleNamespace(
            data=self.rows[self.start : min(self.end + 1, self.start + self.limit)],
            count=len(self.rows),
        )


class RemoteDatasetTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.repository = repository_module.AlunoRepository(
            Path(self.directory.name) / "alunos.json"
        )
        self.remote_settings = replace(
            settings, supabase_url="https://example.invalid", supabase_key="fake"
        )

    def test_supabase_range_reads_the_full_dataset_even_with_lower_server_limit(self):
        rows = [
            {
                "id": str(index),
                "student_name": f"Pessoa {index}",
                "course": "Direito",
                "nome": f"Pessoa {index}",
                "situacao_profissional_atual": "Nenhum vínculo atual identificado",
            }
            for index in range(5001)
        ]
        remote = RemoteQuery(rows)
        with (
            patch.object(repository_module, "settings", self.remote_settings),
            patch.object(repository_module, "get_supabase_client", return_value=remote),
        ):
            result = self.repository.dataset()
        self.assertEqual(len(result["records"]), 5001)
        self.assertEqual(len(remote.calls), 11)
        self.assertEqual(remote.calls[-1][0], 5000)
        self.assertEqual(remote.count_requested, "exact")
        self.assertNotEqual(remote.columns, "*")
        self.assertNotIn("historico_profissional", remote.columns)
        self.assertEqual(result["storage_status"], "supabase")

    def test_remote_empty_is_not_replaced_with_stale_local_records(self):
        self.repository._write_local([record(1)])
        remote = RemoteQuery([])
        with (
            patch.object(repository_module, "settings", self.remote_settings),
            patch.object(repository_module, "get_supabase_client", return_value=remote),
        ):
            result = self.repository.dataset()
        self.assertEqual(result["records"], [])
        self.assertEqual(result["storage_status"], "supabase")

    def test_remote_failure_discards_partial_results_and_warns_about_local_copy(self):
        self.repository._write_local([record(1)])
        with (
            patch.object(repository_module, "settings", self.remote_settings),
            patch.object(
                repository_module, "get_supabase_client", side_effect=RuntimeError("falha técnica")
            ),
            self.assertLogs(repository_module.logger, level="ERROR"),
        ):
            result = self.repository.dataset()
        self.assertEqual(len(result["records"]), 1)
        self.assertEqual(result["storage_status"], "local-fallback")
        self.assertIn("cópia", result["warning"])
        self.assertNotIn("falha técnica", result["warning"])

    def test_delete_uses_remote_identity_and_invalidates_the_cache(self):
        saved = {**record(1), "id": "local-id", "remote_id": 17, "storage_status": "supabase"}
        self.repository._write_local([saved])
        remote = MagicMock()
        self.repository._cache = {"records": [saved]}
        remote.table().delete().eq().execute.return_value = SimpleNamespace(data=[{"id": 17}])
        remote.reset_mock()
        with (
            patch.object(repository_module, "settings", self.remote_settings),
            patch.object(repository_module, "get_supabase_client", return_value=remote),
        ):
            self.assertTrue(self.repository.delete("local-id"))
        remote.table().delete().eq.assert_called_once_with("id", 17)
        self.assertEqual(self.repository._read_local(), [])
        self.assertIsNone(self.repository._cache)

    def test_failed_remote_delete_preserves_local_copy(self):
        saved = {**record(1), "id": "local-id", "remote_id": 17, "storage_status": "supabase"}
        self.repository._write_local([saved])
        with (
            patch.object(repository_module, "settings", self.remote_settings),
            patch.object(
                repository_module, "get_supabase_client", side_effect=RuntimeError("falha simulada")
            ),
            self.assertLogs(repository_module.logger, level="ERROR"),
            self.assertRaisesRegex(RuntimeError, "cópia local foi mantida"),
        ):
            self.repository.delete("local-id")
        self.assertEqual(self.repository._read_local(), [saved])

    def test_numeric_remote_id_is_kept_separate_from_local_id(self):
        incoming = {**record(1), "id": 17}
        with patch.object(repository_module, "settings", self.remote_settings):
            saved = self.repository._upsert_local(incoming)
        self.assertEqual(saved["remote_id"], "17")
        self.assertNotEqual(str(saved["id"]), "17")

    def test_remote_detail_can_be_updated_without_email_or_a_local_copy(self):
        existing = {**record(1), "id": "remote-uuid", "student_email": ""}
        remote = MagicMock()
        remote.table().select().eq().execute.return_value = SimpleNamespace(data=[existing])
        remote.table().update().eq().execute.return_value = SimpleNamespace(data=[existing])
        remote.reset_mock()
        with (
            patch.object(repository_module, "settings", self.remote_settings),
            patch.object(repository_module, "get_supabase_client", return_value=remote),
        ):
            detail = self.repository.get_by_id(existing["id"])
            self.assertEqual(detail["remote_id"], existing["id"])
            saved = self.repository.upsert_by_name(detail)
        self.assertEqual(saved["storage_status"], "supabase")
        remote.table().update().eq.assert_called_once_with("id", existing["id"])
        remote.table().insert.assert_not_called()

    def test_remote_save_does_not_search_or_merge_by_name(self):
        remote = MagicMock()
        remote.table().select().eq().eq().eq().limit().execute.return_value = SimpleNamespace(
            data=[]
        )
        remote.table().insert().execute.return_value = SimpleNamespace(data=[{"id": 18}])
        remote.reset_mock()
        with patch.object(repository_module, "get_supabase_client", return_value=remote):
            self.repository._upsert_supabase(record(1))
        remote.table().insert.assert_called_once()
        remote.table().select.assert_not_called()


if __name__ == "__main__":
    unittest.main()
