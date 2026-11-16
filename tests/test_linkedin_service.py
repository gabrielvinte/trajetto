import copy
import unittest
from dataclasses import replace
from unittest.mock import patch

from fixtures import ANALYSIS, response

from backend.analysis import (
    build_analysis_prompt,
    preserve_certifications,
    preserve_linkedin_evidence,
)
from backend.services import linkedin_service as linkedin


class LinkedInEvidenceTests(unittest.TestCase):
    def test_open_end_dates_override_unknown_and_preserve_both_current_roles(self):
        ended = {
            "title": "Analista anterior",
            "companyName": "Empresa antiga",
            "start": {"year": 2024},
            "end": {"year": 2025, "month": 2},
        }
        active = {
            "title": "Analista",
            "companyName": "Empresa atual",
            "start": {"year": 2026, "month": 4},
            "end": {"year": 0, "month": 0, "day": 0},
        }
        second = {
            "title": "Consultor",
            "companyName": "Empresa parceira",
            "durationParsed": {"present": True, "start": {"year": 2025, "month": 10}},
        }
        sources = {
            "LinkedIn": {
                "fullPositions": [active, second, ended],
                "position": [active, second],
                "currentPositions": [{"companyName": "Empresa atual"}],
            }
        }
        original = {
            **ANALYSIS,
            "situacao_profissional_atual": "Situação não identificada",
            "cargo_atual": "",
            "empresa_atual": "",
            "historico_profissional": [],
        }
        result = preserve_linkedin_evidence(original, sources)
        self.assertEqual(result["situacao_profissional_atual"], "Atuação profissional identificada")
        self.assertEqual(result["cargo_atual"], "Analista")
        self.assertEqual(result["empresa_atual"], "Empresa atual")
        self.assertEqual(
            [item["cargo"] for item in result["historico_profissional"]], ["Analista", "Consultor"]
        )
        self.assertIn("04/2026 até o presente", build_analysis_prompt({}, sources))

    def test_ended_and_undated_positions_do_not_establish_current_activity(self):
        sources = {
            "LinkedIn": {
                "position": [
                    {"title": "Cargo antigo", "end": {"year": 2025}, "isCurrent": True},
                    {"title": "Cargo sem data", "start": {"year": 2025}},
                ],
                "currentPositions": [{"companyName": "Empresa sem cargo"}],
            }
        }
        original = {**ANALYSIS, "situacao_profissional_atual": "Situação não identificada"}
        self.assertEqual(
            preserve_linkedin_evidence(original, sources)["situacao_profissional_atual"],
            "Situação não identificada",
        )

    def test_courses_and_certifications_are_collected_independently_without_truncation(self):
        courses = [{"courseName": f"Curso complementar {i}"} for i in range(24)]
        sources = {
            "LinkedIn": {
                "details": {"courses": {"elements": courses}},
                "courses": [{"name": "curso complementar 0"}],
                "certifications": [{"certificationName": "Certificado documentado"}],
                "skills": [{"name": "Habilidade"}],
            }
        }
        result = preserve_linkedin_evidence({**ANALYSIS, "certificacoes": []}, sources)
        self.assertEqual(len(result["cursos_complementares"]), 24)
        self.assertIn("Curso complementar 23", result["cursos_complementares"])
        self.assertEqual(result["certificacoes"], ["Certificado documentado"])


class LinkedInCertificationTests(unittest.TestCase):
    def setUp(self):
        configuration = replace(linkedin.settings, linkdapi_key="fake-linkedin-key")
        self.configuration = patch.object(linkedin, "settings", configuration)
        self.configuration.start()
        self.addCleanup(self.configuration.stop)

    def collect(self, full, certificates, *, partial=None):
        def request(endpoint, params, **options):
            if endpoint == "/profile/username-to-urn":
                return {"ok": True, "data": {"urn": "urn:li:profile:example"}}
            if endpoint == "/profile/full":
                return copy.deepcopy(full)
            if endpoint == "/profile/certifications":
                self.assertEqual(params, {"urn": "urn:li:profile:example"})
                self.assertFalse(options["retry_transient"])
                return copy.deepcopy(certificates)
            if endpoint == "/profile/details":
                return {"ok": True, "data": partial or {"firstName": "Pessoa"}}
            if endpoint in {"/profile/full-experience", "/profile/education"}:
                return {"ok": True, "data": [{"name": "Experiência ou formação"}]}
            self.fail(f"Endpoint inesperado: {endpoint}")

        with patch.object(linkedin, "_request", side_effect=request) as call:
            result = linkedin.get_linkedin_data("https://www.linkedin.com/in/pessoa-teste/")
        return result, call

    def test_empty_full_profile_section_is_supplemented_by_dedicated_endpoint(self):
        result, call = self.collect(
            {"ok": True, "data": {"certifications": []}},
            {
                "ok": True,
                "data": {
                    "certifications": [
                        {"certificationName": "Certificação A", "issuedBy": "Emissor"}
                    ]
                },
            },
        )
        self.assertEqual(result["certifications"][0]["certificationName"], "Certificação A")
        self.assertEqual(result["_trajetto_integracao"]["certificacoes"]["quantidade"], 1)
        self.assertEqual(call.call_count, 3)

    def test_complete_profile_with_certifications_does_not_spend_an_extra_call(self):
        result, call = self.collect(
            {"ok": True, "data": {"certifications": [{"name": "Certificação A"}]}}, {}
        )
        self.assertEqual(call.call_count, 2)
        self.assertEqual(result["certifications"], [{"name": "Certificação A"}])

    def test_partial_collection_fetches_certifications_alongside_experience_and_education(self):
        result, call = self.collect(
            {"ok": False, "erro": "falha simulada"},
            {"ok": True, "data": {"certifications": [{"certificationName": "Certificação B"}]}},
        )
        self.assertEqual(result["_trajetto_integracao"]["modo"], "fallback_parcial")
        self.assertIn("experience", result)
        self.assertIn("education", result)
        self.assertEqual(result["certifications"][0]["certificationName"], "Certificação B")
        self.assertEqual(
            sum(args.args[0] == "/profile/certifications" for args in call.call_args_list), 1
        )

    def test_certifications_already_in_details_are_reused_without_an_extra_call(self):
        result, call = self.collect(
            {"ok": False, "erro": "falha simulada"},
            {},
            partial={"certifications": [{"name": "Certificação nos detalhes"}]},
        )
        self.assertEqual(result["certifications"], [{"name": "Certificação nos detalhes"}])
        self.assertFalse(
            any(args.args[0] == "/profile/certifications" for args in call.call_args_list)
        )

    def test_certification_failure_preserves_profile_and_adds_a_readable_limitation(self):
        result, _ = self.collect(
            {"ok": True, "data": {"firstName": "Pessoa", "certifications": []}},
            {"ok": False, "erro": "falha técnica simulada"},
        )
        self.assertEqual(result["firstName"], "Pessoa")
        self.assertEqual(result["_trajetto_integracao"]["certificacoes"]["status"], "indisponivel")
        final = preserve_certifications(ANALYSIS, {"LinkedIn": result})
        self.assertIn("seção de certificações", final["limitacoes"][0])
        self.assertNotIn("falha técnica", final["limitacoes"][0])

    def test_successful_empty_section_is_distinct_from_a_failed_request(self):
        result, _ = self.collect(
            {"ok": True, "data": {"certifications": []}},
            {"ok": True, "data": {"certifications": []}},
        )
        self.assertEqual(
            result["_trajetto_integracao"]["certificacoes"],
            {"status": "nenhuma_retornada", "quantidade": 0},
        )
        self.assertEqual(preserve_certifications(ANALYSIS, {"LinkedIn": result})["limitacoes"], [])

    def test_unexpected_certification_response_is_not_treated_as_no_certifications(self):
        result, _ = self.collect({"ok": True, "data": {}}, {"ok": True, "data": {"other": []}})
        self.assertEqual(result["_trajetto_integracao"]["certificacoes"]["status"], "indisponivel")

    def test_no_urn_does_not_send_an_invalid_dedicated_request(self):
        with patch.object(linkedin, "_request") as call:
            result = linkedin._complete_certifications({}, "")
        call.assert_not_called()
        self.assertEqual(result["_trajetto_integracao"]["certificacoes"]["status"], "indisponivel")

    def test_empty_certifications_envelope_is_a_valid_api_response(self):
        with patch.object(
            linkedin.requests,
            "get",
            return_value=response({"success": True, "data": {"certifications": []}}),
        ) as get:
            result = linkedin._request(
                "/profile/certifications", {"urn": "example"}, retry_transient=False
            )
        self.assertTrue(result["ok"])
        self.assertEqual(result["data"], {"certifications": []})
        self.assertEqual(get.call_args.kwargs["headers"]["X-linkdapi-apikey"], "fake-linkedin-key")

    def test_malformed_metadata_and_name_do_not_hide_a_valid_official_title(self):
        for metadata in [
            "unexpected",
            {"certificacoes": "unexpected"},
            {"certificacoes": ["unexpected"]},
        ]:
            result = preserve_certifications(
                ANALYSIS,
                {
                    "LinkedIn": {
                        "_trajetto_integracao": metadata,
                        "certifications": [
                            {"name": {"invalid": True}, "certificationName": "Título válido"}
                        ],
                    }
                },
            )
            self.assertEqual(result["certificacoes"], ["Título válido"])
            self.assertIn("LinkedIn", result["redes_analisadas"])


if __name__ == "__main__":
    unittest.main()
