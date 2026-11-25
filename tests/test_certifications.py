import copy
import unittest
from unittest.mock import patch

from fixtures import ANALYSIS, SOURCES, STUDENT, collection

from backend import analysis
from backend.services import analysis_service, pdf_service


class CertificationPreservationTests(unittest.TestCase):
    def result(self, certificates=None):
        return {**copy.deepcopy(ANALYSIS), "certificacoes": certificates or []}

    def test_all_explicit_linkedin_certifications_survive_an_empty_agent_list(self):
        sources = {
            "LinkedIn": {
                "certifications": [
                    {"name": "AWS Cloud Practitioner", "authority": "AWS"},
                    {"name": "Professional Scrum Master", "company": {"name": "Scrum.org"}},
                    {"name": "Segurança da Informação", "start": {"year": 2024}},
                ]
            }
        }
        result = analysis.preserve_certifications(self.result(), sources)
        self.assertEqual(
            result["certificacoes"],
            ["AWS Cloud Practitioner", "Professional Scrum Master", "Segurança da Informação"],
        )

    def test_official_certification_name_field_is_preserved(self):
        sources = {
            "LinkedIn": {
                "certifications": [
                    {"certificationName": "Certificação Profissional", "issuedBy": "Emissor"}
                ]
            }
        }
        result = analysis.preserve_certifications(self.result(), sources)
        self.assertEqual(result["certificacoes"], ["Certificação Profissional"])

    def test_issuer_suffix_does_not_duplicate_a_collected_certificate(self):
        original = self.result(["Flutter - Udemy", "Java - DIO", "Curso - Avançado"])
        sources = {
            "LinkedIn": {
                "certifications": [
                    {"name": "Flutter", "authority": "Udemy"},
                    {"name": "Java", "company": {"name": "DIO"}},
                    {"name": "Curso", "authority": "Udemy"},
                ]
            }
        }
        result = analysis.preserve_certifications(original, sources)
        self.assertEqual(
            result["certificacoes"], ["Flutter - Udemy", "Java - DIO", "Curso - Avançado", "Curso"]
        )

    def test_nested_partial_collection_preserves_certifications(self):
        sources = {
            "LinkedIn": {
                "details": {
                    "certifications": [
                        {"name": "Certificação no perfil parcial"},
                        {"certificationName": "Outra certificação"},
                    ]
                }
            }
        }
        result = analysis.preserve_certifications(self.result(), sources)
        self.assertEqual(
            result["certificacoes"], ["Certificação no perfil parcial", "Outra certificação"]
        )

    def test_duplicates_differing_in_case_and_spacing_appear_once(self):
        original = self.result(["Curso A", "Curso B"])
        sources = {
            "LinkedIn": {
                "certifications": [
                    {"name": "  curso   a  "},
                    {"certificationName": "CURSO B"},
                    {"name": "  Curso   C "},
                    {"name": "curso c"},
                ]
            }
        }
        result = analysis.preserve_certifications(original, sources)
        self.assertEqual(result["certificacoes"], ["Curso A", "Curso B", "Curso C"])

    def test_partial_agent_list_is_completed_without_losing_other_sources(self):
        sources = {
            "LinkedIn": {
                "certifications": [
                    {"name": "Certificação A"},
                    {"name": "Certificação B"},
                ]
            },
            "Lattes": {"formacao_academica": []},
        }
        result = analysis.preserve_certifications(
            self.result(["Certificação do Lattes", "Certificação A"]), sources
        )
        self.assertEqual(
            result["certificacoes"],
            ["Certificação do Lattes", "Certificação A", "Certificação B"],
        )

    def test_experience_education_courses_and_skills_are_not_certifications(self):
        sources = {
            "LinkedIn": {
                "fullPositions": [{"name": "Empresa Exemplo", "title": "Analista"}],
                "educations": [{"name": "Graduação", "schoolName": "Instituição"}],
                "courses": [{"name": "Curso sem certificação informada"}],
                "skills": [{"name": "Python"}],
                "details": {"name": "Pessoa Teste"},
            }
        }
        result = analysis.preserve_certifications(self.result(), sources)
        self.assertEqual(result["certificacoes"], [])

    def test_missing_or_malformed_titles_are_not_invented(self):
        sources = {
            "LinkedIn": {
                "certifications": [
                    {},
                    {"authority": "Somente o emissor"},
                    {"name": None},
                    {"name": {}},
                    {"certificationName": []},
                    None,
                    123,
                    {"name": "Certificação válida"},
                ]
            }
        }
        result = analysis.preserve_certifications(self.result(), sources)
        self.assertEqual(result["certificacoes"], ["Certificação válida"])

    def test_original_sources_and_agent_result_are_not_modified(self):
        original = self.result(["Certificação já analisada"])
        sources = {"LinkedIn": {"certifications": [{"name": "Certificação coletada"}]}}
        before_result, before_sources = copy.deepcopy(original), copy.deepcopy(sources)
        result = analysis.preserve_certifications(original, sources)
        self.assertEqual(original, before_result)
        self.assertEqual(sources, before_sources)
        self.assertIsNot(result, original)
        self.assertIsNot(result["certificacoes"], original["certificacoes"])

    def test_empty_linkedin_section_keeps_existing_certifications(self):
        result = analysis.preserve_certifications(
            self.result(["Certificação de outra fonte"]), {"LinkedIn": {"certifications": []}}
        )
        self.assertEqual(result["certificacoes"], ["Certificação de outra fonte"])

    def test_malformed_metadata_does_not_discard_known_certifications(self):
        for metadata in ["formato antigo", {"certificacoes": "indisponivel"}]:
            with self.subTest(metadata=metadata):
                sources = {
                    "LinkedIn": {
                        "certifications": [{"name": "Certificação válida"}],
                        "_trajetto_integracao": metadata,
                    }
                }
                result = analysis.preserve_certifications(self.result(), sources)
                self.assertEqual(result["certificacoes"], ["Certificação válida"])

    def test_official_title_is_used_when_a_legacy_name_is_not_text(self):
        sources = {
            "LinkedIn": {
                "certifications": [
                    {"name": {"formato": "antigo"}, "certificationName": "Título oficial"}
                ]
            }
        }
        result = analysis.preserve_certifications(self.result(), sources)
        self.assertEqual(result["certificacoes"], ["Título oficial"])


class CertificationPipelineTests(unittest.TestCase):
    def test_prompt_includes_all_collected_certification_names(self):
        sources = copy.deepcopy(SOURCES)
        sources["LinkedIn"]["certifications"] = [
            {"name": f"Certificação de teste {index}"} for index in range(25)
        ]
        prompt = analysis.build_analysis_prompt(STUDENT, sources)
        for item in sources["LinkedIn"]["certifications"]:
            self.assertIn(item["name"], prompt)

    def run_collection(self):
        data = collection()
        data["sources"]["LinkedIn"]["certifications"] = [
            {"name": "Certificação preservada A"},
            {"certificationName": "Certificação preservada B"},
        ]
        with (
            patch.object(analysis_service, "ensure_agent_configured"),
            patch.object(analysis_service, "collect_configured_sources", return_value=data),
            patch.object(analysis_service, "suggest_organization_type", return_value=None),
            patch.object(
                analysis_service, "analyze_with_agent", return_value=copy.deepcopy(ANALYSIS)
            ) as agent,
        ):
            result = analysis_service.run_analysis(STUDENT)
        self.assertEqual(agent.call_args.args[1], data["sources"])
        return result

    def test_analysis_retains_collected_certifications_even_when_agent_omits_them(self):
        result = self.run_collection()
        self.assertEqual(
            result["extracted_content"]["certificacoes"],
            ["Certificação preservada A", "Certificação preservada B"],
        )
        self.assertEqual(len(result["raw_data"]["LinkedIn"]["certifications"]), 2)

    def test_individual_pdf_receives_preserved_certifications(self):
        result = self.run_collection()
        payload = {
            "student_name": STUDENT["name"],
            "course": STUDENT["course"],
            "extracted_content": result["extracted_content"],
        }
        with patch.object(pdf_service, "_bullets", wraps=pdf_service._bullets) as bullets:
            pdf, filename = pdf_service.build_egresso_pdf(payload)
        certificate_calls = [
            call
            for call in bullets.call_args_list
            if call.args and call.args[0] == result["extracted_content"]["certificacoes"]
        ]
        self.assertTrue(certificate_calls)
        self.assertTrue(pdf.startswith(b"%PDF"))
        self.assertTrue(filename.endswith(".pdf"))


if __name__ == "__main__":
    unittest.main()
