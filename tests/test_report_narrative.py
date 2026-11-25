import copy
import json
import unittest

from fixtures import ANALYSIS, SOURCES, STUDENT

from backend.followup import QUESTIONS, UNKNOWN, empty_answers, ground_followup
from backend.validation import validate_saved_record


class ReportNarrativeTests(unittest.TestCase):
    def setUp(self):
        self.content = copy.deepcopy(ANALYSIS)
        self.sources = copy.deepcopy(SOURCES)
        self.sources["LinkedIn"]["fullPositions"][0].update(
            employmentType="CLT",
            organizationType="Privada",
            description="Desenvolvimento e manutenção de sistemas de informação.",
        )
        self.sources["Lattes"] = {
            "formacao_academica": [
                {
                    "tipo": "Mestrado em Computação",
                    "nome_instituicao": "Universidade Teste",
                    "ano_inicio": "2023",
                    "ano_conclusao": "2025",
                }
            ]
        }

    def answer(self, key, answer, paths, source="LinkedIn"):
        citations = []
        for path in paths:
            value = self.sources[source]
            for part in path[1:].split("/"):
                value = value[int(part)] if isinstance(value, list) else value[part]
            citations.append(
                {
                    "fonte": source,
                    "campo": path,
                    "trecho": value if isinstance(value, str) else json.dumps(value),
                }
            )
        self.content["respostas_acompanhamento"][key] = {
            "resposta": answer,
            "evidencias": citations,
        }

    def result(self):
        return ground_followup(self.content, self.sources, STUDENT)

    def test_verified_facts_are_integrated_into_detailed_narrative(self):
        self.answer("modalidade_atuacao", "Empregado", ["/fullPositions/0/employmentType"])
        self.answer("tipo_organizacao", "Privada", ["/fullPositions/0/organizationType"])
        self.answer("atua_area_formacao", "Relacionada", ["/fullPositions/0/title"])
        self.answer(
            "pos_graduacao",
            "Concluída",
            [
                f"/formacao_academica/0/{field}"
                for field in self.sources["Lattes"]["formacao_academica"][0]
            ],
            source="Lattes",
        )
        self.sources["LinkedIn"]["summary"] = "Registro CREA-MA 123456"
        self.answer("registro_conselho", "Registro identificado", ["/summary"])
        result = self.result()
        self.assertIn(
            "Desenvolvedor em Empresa Teste (2023 até o presente)", result["insercao_profissional"]
        )
        self.assertIn("modalidade documentada é emprego", result["insercao_profissional"])
        self.assertIn("privada", result["insercao_profissional"])
        self.assertIn("manutenção de sistemas", result["relacao_graduacao_mercado"])
        self.assertIn("Sistemas de Informação", result["relacao_graduacao_mercado"])
        self.assertIn("Universidade Teste", result["continuidade_formativa"])
        self.assertIn("2023 a 2025", result["continuidade_formativa"])
        self.assertIn("CREA-MA 123456", result["registro_profissional"])
        self.assertIn("não confirma sua regularidade", result["registro_profissional"])
        text = " ".join(
            result[field]
            for field in (
                "resumo_trajetoria",
                "insercao_profissional",
                "relacao_graduacao_mercado",
                "desenvolvimento_profissional",
                "continuidade_formativa",
                "registro_profissional",
                "conclusao_institucional",
            )
        )
        for question, _ in QUESTIONS.values():
            self.assertNotIn(question, text)
        self.assertNotIn("?", text)

    def test_unknown_facts_do_not_become_negative_assertions_or_employment(self):
        self.sources = {}
        result = self.result()
        self.assertNotIn("atua atualmente", result["resumo_trajetoria"])
        self.assertNotIn("desempregado", result["resumo_trajetoria"])
        self.assertIn("não significa ausência de estudos", result["continuidade_formativa"])
        self.assertIn("Não foi localizado registro explícito", result["registro_profissional"])
        self.assertNotIn("não possui registro", result["registro_profissional"])
        self.assertEqual(result["modalidade_profissional"], "")

    def test_causal_declaration_is_attributed_and_not_built_from_isolated_markers(self):
        statement = "O curso do CEST contribuiu para minha contratação atual na Empresa Teste."
        self.sources["LinkedIn"]["fullPositions"][0]["description"] = statement
        self.answer(
            "contribuicao_contratacao",
            "Sim",
            ["/fullPositions/0/description", "/fullPositions/0/isCurrent"],
        )
        text = self.result()["relacao_graduacao_mercado"]
        self.assertIn("Há declaração do egresso", text)
        self.assertIn(statement, text)
        self.assertNotIn("true", text)

    def test_all_current_roles_are_described_without_inventing_a_transition(self):
        self.sources["LinkedIn"]["fullPositions"].append(
            {
                "title": "Professor",
                "companyName": "Instituição Teste",
                "isCurrent": True,
                "start": {"year": 2024},
            }
        )
        result = self.result()
        self.assertIn("2 atuações em curso", result["insercao_profissional"])
        self.assertIn("Professor em Instituição Teste", result["insercao_profissional"])
        self.assertIn("Desenvolvedor em Empresa Teste", result["insercao_profissional"])
        self.assertIn("não estabelecem uma transição", result["desenvolvimento_profissional"])

    def test_derived_narrative_fields_cannot_be_saved_as_objects(self):
        for field in (
            "desenvolvimento_profissional",
            "registro_profissional",
            "modalidade_profissional",
            "situacao_pos_graduacao",
        ):
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate_saved_record(
                    {
                        "student_name": "Pessoa Teste",
                        "extracted_content": {field: {"objeto": "inválido"}},
                    }
                )


class SparseReportRegressionTests(unittest.TestCase):
    def setUp(self):
        self.student = {**STUDENT, "graduation_year": "2026"}
        self.content = {
            **copy.deepcopy(ANALYSIS),
            "cargo_atual": "Técnico de suporte de informática",
            "empresa_atual": "CEST",
            "respostas_acompanhamento": empty_answers(),
            "certificacoes": ["Flutter - Udemy", "Java - DIO"],
            "limitacoes": [
                "Não há certificações identificadas.",
                "O primeiro emprego não foi identificado.",
                "O agente não confirmou consultas no Google nesta análise.",
            ],
        }
        # O provedor devolve metadados antes do título, sem isCurrent e com
        # término zerado. Esse formato fazia o apêndice selecionar logos e IDs.
        self.sources = {
            "LinkedIn": {
                "fullPositions": [
                    {
                        "companyId": "12345",
                        "companyLogo": "https://example.org/logo.png",
                        "companyURL": "https://example.org/",
                        "companyUsername": "example",
                        "companyIndustry": "Higher Education",
                        "companyStaffCountRange": "201 - 500",
                        "companyName": "CEST",
                        "employmentType": "Full-time",
                        "start": {"year": 2026, "month": 10},
                        "end": {"year": 0, "month": 0, "day": 0},
                        "title": "Técnico de suporte de informática",
                        "description": "",
                    },
                    {
                        "title": "Bolsista em desenvolvimento de software",
                        "companyName": "CEST",
                        "description": "Manutenção de sistema em ScriptCase e PHP com banco de questões.",
                        "start": {"year": 2025, "month": 1},
                        "end": {"year": 2026, "month": 10},
                    },
                    {
                        "title": "Diretor financeiro",
                        "companyName": "Organização Exemplo",
                        "description": "",
                        "start": {"year": 2025, "month": 10},
                        "end": {"year": 0, "month": 0, "day": 0},
                    },
                    {
                        "title": "Estagiário",
                        "companyName": "Escola Exemplo",
                        "description": "Desenvolvimento de aplicação em Unreal Engine com integração de APIs de IA.",
                        "start": {"year": 2024, "month": 4},
                        "end": {"year": 2024, "month": 6},
                    },
                ],
                "educations": [
                    {
                        "degree": "Bacharelado",
                        "fieldOfStudy": "Sistemas de Informação ",
                        "schoolName": "CEST",
                        "start": {"year": 2023},
                        "end": {"year": 2027},
                    }
                ],
                "certifications": [
                    {"name": "Flutter", "authority": "Udemy"},
                    {"name": "Java", "company": {"name": "DIO"}},
                ],
            }
        }

    def result(self):
        return ground_followup(self.content, self.sources, self.student)

    def test_sparse_model_still_produces_evidence_based_career_comparison(self):
        result = self.result()
        self.assertEqual(result["atuacao_atual_relacao_formacao"], "Relacionada")
        self.assertEqual(result["classificacao_relacao_formacao"], "Parcial")
        comparison = result["relacao_graduacao_mercado"]
        for fact in (
            "PHP",
            "ScriptCase",
            "Unreal Engine",
            "banco de questões",
            "Diretor financeiro",
        ):
            self.assertIn(fact, comparison)
        self.assertNotIn("Não há dados suficientes", comparison)
        self.assertTrue(result["evidencias_relacao_formacao"])
        for key in (
            "contribuicao_contratacao",
            "relacao_mudanca_formacao",
            "mudanca_apos_formacao",
        ):
            self.assertEqual(result["respostas_acompanhamento"][key]["resposta"], UNKNOWN)

    def test_evidence_contains_job_facts_instead_of_logos_and_identifiers(self):
        result = self.result()
        citations = result["respostas_acompanhamento"]["situacao_profissional"]["evidencias"]
        self.assertTrue(any(item["campo"].endswith("/title") for item in citations))
        self.assertTrue(any("/start/year" in item["campo"] for item in citations))
        text = json.dumps(result["evidencias"], ensure_ascii=False)
        for excluded in ("companyId", "companyLogo", "companyUsername", "companyStaffCountRange"):
            self.assertNotIn(excluded, text)
        self.assertIn("/fullPositions/1/description", text)

    def test_graduation_discrepancy_is_explicit_without_asserting_completion(self):
        result = self.result()
        self.assertIn("2027", result["resumo_trajetoria"])
        self.assertNotIn("concluída em 2026", result["resumo_trajetoria"])
        self.assertIn("2026", result["limitacoes"][0])
        self.assertIn("2027", result["limitacoes"][0])
        self.assertIn("divergência", result["conclusao_institucional"])
        self.assertEqual(result["situacao_continuidade_academica"], "Não identificada")
        self.assertEqual(result["formacoes_detectadas"], [])

    def test_schedule_does_not_become_a_legal_employment_classification(self):
        result = self.result()
        self.assertEqual(result["regime_trabalho"], "Tempo integral")
        self.assertEqual(result["modalidade_profissional"], "")
        self.assertEqual(
            result["respostas_acompanhamento"]["modalidade_atuacao"]["resposta"], UNKNOWN
        )
        self.assertIn("tempo integral", result["insercao_profissional"])

    def test_certificates_and_limitations_are_consolidated_without_mutation(self):
        original_content, original_sources = (
            copy.deepcopy(self.content),
            copy.deepcopy(self.sources),
        )
        result = self.result()
        self.assertEqual(result["certificacoes"], ["Flutter - Udemy", "Java - DIO"])
        self.assertNotIn("Não há certificações identificadas.", result["limitacoes"])
        self.assertNotIn("O primeiro emprego não foi identificado.", result["limitacoes"])
        self.assertTrue(any("Google" in item for item in result["limitacoes"]))
        self.assertEqual(self.content, original_content)
        self.assertEqual(self.sources, original_sources)
        self.assertEqual(ground_followup(result, self.sources, self.student), result)

    def test_same_year_roles_are_ordered_by_month(self):
        roles = self.result()["historico_profissional"]
        self.assertEqual(
            [item["cargo"] for item in roles[:3]],
            [
                "Técnico de suporte de informática",
                "Diretor financeiro",
                "Bolsista em desenvolvimento de software",
            ],
        )

    def test_another_current_role_does_not_supply_the_selected_roles_relation(self):
        self.content.update(cargo_atual="Diretor financeiro", empresa_atual="Organização Exemplo")
        result = self.result()
        self.assertEqual(result["atuacao_atual_relacao_formacao"], "Não identificada")
        self.assertIn("PHP", result["relacao_graduacao_mercado"])

    def test_skills_and_an_unrelated_course_do_not_imply_current_compatibility(self):
        self.student["course"] = "Direito"
        self.assertEqual(self.result()["atuacao_atual_relacao_formacao"], "Não identificada")
        self.student["course"] = "Sistemas de Informação"
        self.sources["LinkedIn"]["fullPositions"] = [
            {
                "title": "Assistente",
                "companyName": "Empresa Teste",
                "isCurrent": True,
            }
        ]
        self.sources["LinkedIn"]["skills"] = [{"name": "PHP"}]
        self.assertEqual(self.result()["atuacao_atual_relacao_formacao"], "Não identificada")


if __name__ == "__main__":
    unittest.main()
