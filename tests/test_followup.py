import copy
import json
import unittest
from unittest.mock import patch

from fixtures import ANALYSIS, STUDENT
from jsonschema import Draft202012Validator

from backend.analysis import ANALYSIS_JSON_SCHEMA, build_analysis_prompt
from backend.followup import CONFLICT, QUESTIONS, UNKNOWN, empty_answers, ground_followup
from backend.services import aluno_service, pdf_service


class FollowupTests(unittest.TestCase):
    def setUp(self):
        self.source = {
            "LinkedIn": {
                "fullPositions": [
                    {
                        "title": "Analista de sistemas",
                        "companyName": "Empresa Teste",
                        "isCurrent": True,
                        "start": {"year": 2023},
                        "employmentType": "CLT",
                        "organizationType": "Privada",
                    }
                ],
                "summary": "Formei-me em Sistemas de Informação no CEST em 2022.",
            }
        }
        self.content = {**copy.deepcopy(ANALYSIS), "respostas_acompanhamento": empty_answers()}

    def citation(self, path, *, source="LinkedIn"):
        value = self.source[source]
        for part in path[1:].split("/"):
            part = part.replace("~1", "/").replace("~0", "~")
            value = value[int(part)] if isinstance(value, list) else value[part]
        return {
            "fonte": source,
            "campo": path,
            "trecho": value if isinstance(value, str) else json.dumps(value),
        }

    def answer(self, key, response, *paths, source="LinkedIn"):
        self.content["respostas_acompanhamento"][key] = {
            "resposta": response,
            "evidencias": [self.citation(path, source=source) for path in paths],
        }

    def result(self):
        return ground_followup(self.content, self.source, STUDENT)

    def response(self, key):
        return self.result()["respostas_acompanhamento"][key]["resposta"]

    def test_new_agent_contract_requires_every_question_and_valid_answer(self):
        validator = Draft202012Validator(ANALYSIS_JSON_SCHEMA["schema"])
        self.assertFalse(list(validator.iter_errors(self.content)))
        del self.content["respostas_acompanhamento"]["pos_graduacao"]
        self.assertTrue(list(validator.iter_errors(self.content)))

    def test_active_structured_role_survives_agent_omission(self):
        result = self.result()
        self.assertEqual(result["situacao_profissional_atual"], "Atuação profissional identificada")
        self.assertTrue(result["respostas_acompanhamento"]["situacao_profissional"]["evidencias"])

    def test_unknown_and_closed_roles_are_not_current_or_unemployment(self):
        for fields in [{"isCurrent": False}, {"isCurrent": True, "end": {"year": 2024}}]:
            with self.subTest(fields=fields):
                self.source["LinkedIn"]["fullPositions"][0].update(fields)
                self.answer(
                    "situacao_profissional",
                    "Atuação profissional identificada",
                    "/fullPositions/0/title",
                )
                result = self.result()
                self.assertEqual(result["situacao_profissional_atual"], "Situação não identificada")
                self.assertFalse(result["cargo_atual"])
                self.assertNotIn("Atua como", result["resumo_trajetoria"])

    def test_fake_field_fake_quote_and_metadata_are_discarded(self):
        for citation in [
            {"fonte": "LinkedIn", "campo": "/not-real", "trecho": "CLT"},
            {
                "fonte": "LinkedIn",
                "campo": "/fullPositions/0/employmentType",
                "trecho": "Empreendedor",
            },
            {"fonte": "LinkedIn", "campo": "/_metadata/status", "trecho": "CLT"},
        ]:
            with self.subTest(citation=citation):
                self.source["LinkedIn"]["_metadata"] = {"status": "CLT"}
                self.content["respostas_acompanhamento"]["modalidade_atuacao"] = {
                    "resposta": "Empregado",
                    "evidencias": [citation],
                }
                self.assertEqual(self.response("modalidade_atuacao"), UNKNOWN)

    def test_employment_and_ownership_require_specific_current_evidence(self):
        self.answer("modalidade_atuacao", "Empregado", "/fullPositions/0/employmentType")
        self.assertEqual(self.response("modalidade_atuacao"), "Empregado")
        self.source["LinkedIn"]["fullPositions"][0]["title"] = "CEO"
        self.answer("modalidade_atuacao", "Empreendedor", "/fullPositions/0/title")
        self.assertEqual(self.response("modalidade_atuacao"), UNKNOWN)
        self.source["LinkedIn"]["fullPositions"][0]["title"] = "Sócio fundador"
        self.answer("modalidade_atuacao", "Empreendedor", "/fullPositions/0/title")
        self.assertEqual(self.response("modalidade_atuacao"), "Empreendedor")

    def test_hospital_name_does_not_establish_legal_nature(self):
        self.source["LinkedIn"]["fullPositions"][0]["companyName"] = "Hospital Público Exemplo"
        self.answer("tipo_organizacao", "Pública", "/fullPositions/0/companyName")
        self.assertEqual(self.response("tipo_organizacao"), UNKNOWN)
        self.answer("tipo_organizacao", "Privada", "/fullPositions/0/organizationType")
        self.assertEqual(self.response("tipo_organizacao"), "Privada")

    def test_organization_nature_cannot_be_taken_from_another_simultaneous_role(self):
        self.source["LinkedIn"]["fullPositions"].append(
            {
                "title": "Professor",
                "companyName": "Universidade",
                "isCurrent": True,
                "organizationType": "Pública",
                "start": {"year": 2020},
            }
        )
        self.answer("tipo_organizacao", "Pública", "/fullPositions/1/organizationType")
        self.assertEqual(self.response("tipo_organizacao"), UNKNOWN)

    def test_causal_contribution_cannot_come_from_chronology_or_generic_degree(self):
        for text in [
            "Após concluir Sistemas de Informação no CEST, fui contratado em 2023.",
            "O diploma era requisito da contratação.",
            "O curso de outra instituição contribuiu para minha contratação.",
        ]:
            self.source["LinkedIn"]["summary"] = text
            self.answer("contribuicao_contratacao", "Sim", "/summary")
            self.assertEqual(self.response("contribuicao_contratacao"), UNKNOWN)

    def test_negation_cannot_be_removed_from_causal_evidence(self):
        text = "O curso do CEST não contribuiu para minha contratação atual na Empresa Teste."
        self.source["LinkedIn"]["summary"] = text
        self.answer("contribuicao_contratacao", "Sim", "/summary")
        self.assertEqual(self.response("contribuicao_contratacao"), UNKNOWN)
        self.answer("contribuicao_contratacao", "Não", "/summary")
        self.assertEqual(self.response("contribuicao_contratacao"), "Não")
        self.content["respostas_acompanhamento"]["contribuicao_contratacao"]["evidencias"][0][
            "trecho"
        ] = text.replace("não ", "")
        self.assertEqual(self.response("contribuicao_contratacao"), UNKNOWN)

    def test_open_to_work_does_not_establish_unemployment(self):
        self.source["LinkedIn"]["fullPositions"] = []
        self.source["LinkedIn"]["summary"] = (
            "Open to work. Buscando novas oportunidades atualmente."
        )
        self.answer("situacao_profissional", "Desemprego informado", "/summary")
        self.assertEqual(self.response("situacao_profissional"), UNKNOWN)

    def test_explicit_unemployment_conflicting_with_current_role_remains_unresolved(self):
        self.source["LinkedIn"]["summary"] = "Atualmente estou desempregado."
        self.answer("situacao_profissional", "Desemprego informado", "/summary")
        self.assertEqual(self.response("situacao_profissional"), CONFLICT)
        self.assertEqual(self.result()["situacao_profissional_atual"], "Situação não identificada")

    def test_lattes_current_education_is_not_employment(self):
        self.source["LinkedIn"]["fullPositions"] = []
        paths = self.postgraduate(ano_conclusao="Atual")
        self.answer(
            "situacao_profissional", "Atuação profissional identificada", *paths, source="Lattes"
        )
        self.assertEqual(self.response("situacao_profissional"), UNKNOWN)

    def test_lattes_professional_role_and_current_period_are_supported(self):
        self.source["LinkedIn"]["fullPositions"] = []
        self.source["Lattes"] = {
            "atuacao_profissional": [
                {
                    "cargo_funcao": "Professor",
                    "instituicao_nome": "Universidade Teste",
                    "ano_fim": "Atual",
                    "vinculo": "Servidor público",
                }
            ]
        }
        paths = [
            f"/atuacao_profissional/0/{field}"
            for field in self.source["Lattes"]["atuacao_profissional"][0]
        ]
        self.answer(
            "situacao_profissional", "Atuação profissional identificada", *paths, source="Lattes"
        )
        self.assertEqual(
            self.response("situacao_profissional"), "Atuação profissional identificada"
        )
        self.assertEqual(self.result()["cargo_atual"], "Professor")
        self.assertEqual(self.result()["empresa_atual"], "Universidade Teste")

    def postgraduate(self, **fields):
        self.source["Lattes"] = {
            "formacao_academica": [
                {
                    "tipo": "Mestrado",
                    "nome_instituicao": "Universidade Teste",
                    "ano_inicio": "2023",
                    "ano_conclusao": "2025",
                    **fields,
                }
            ]
        }
        paths = [
            f"/formacao_academica/0/{key}" for key in self.source["Lattes"]["formacao_academica"][0]
        ]
        return paths

    def test_postgraduate_study_requires_academic_record_institution_dates_and_status(self):
        paths = self.postgraduate()
        self.answer("pos_graduacao", "Concluída", *paths, source="Lattes")
        self.assertEqual(self.response("pos_graduacao"), "Concluída")
        self.assertEqual(self.result()["situacao_continuidade_academica"], "Identificada")
        for end in ["", "2027", "2021"]:
            self.source["Lattes"]["formacao_academica"][0]["ano_conclusao"] = end
            self.answer("pos_graduacao", "Concluída", *paths, source="Lattes")
            self.assertEqual(self.response("pos_graduacao"), UNKNOWN)
        self.source["Lattes"]["formacao_academica"][0]["ano_conclusao"] = "Atual"
        self.answer("pos_graduacao", "Em andamento", *paths, source="Lattes")
        self.assertEqual(self.response("pos_graduacao"), "Em andamento")

    def test_postgraduate_answers_and_education_panels_remain_consistent(self):
        paths = self.postgraduate()
        self.answer("pos_graduacao", "Concluída", *paths, source="Lattes")
        result = self.result()
        self.assertEqual(
            result["respostas_acompanhamento"]["continuidade_academica"]["resposta"],
            "Estudos posteriores identificados",
        )
        self.assertEqual(result["formacoes_detectadas"][0]["curso"], "Mestrado")
        self.assertEqual(result["formacoes_detectadas"][0]["periodo"], "2023 a 2025")
        self.assertEqual(result, ground_followup(result, self.source, STUDENT))

    def test_structured_specialization_survives_missing_model_citations(self):
        self.source["LinkedIn"]["educations"] = [
            {
                "degree": "Pós-graduação Lato Sensu - Especialização",
                "fieldOfStudy": "Gestão de Dados",
                "schoolName": "Instituto Exemplo",
                "start": {"year": 2024, "month": 7, "day": 0},
                "end": {"year": 2025, "month": 3, "day": 0},
            }
        ]
        self.source["Lattes"] = {
            "formacao_academica": [
                {
                    "tipo": "Especialização em Gestão de Dados.",
                    "nome_instituicao": "Instituto Exemplo",
                    "ano_inicio": "2024",
                    "ano_conclusao": "2025",
                },
                {
                    "tipo": "Graduação em Sistemas de Informação.",
                    "nome_instituicao": "Centro Universitário Santa Terezinha (CEST)",
                    "ano_inicio": "2019",
                    "ano_conclusao": "2023",
                },
            ],
        }
        result = self.result()
        self.assertEqual(result["situacao_continuidade_academica"], "Identificada")
        self.assertEqual(result["situacao_pos_graduacao"], "Concluída")
        self.assertEqual(len(result["formacoes_detectadas"]), 1)
        self.assertEqual(result["formacoes_detectadas"][0]["periodo"], "2024 a 2025")
        self.assertIn("Gestão de Dados", result["formacoes_detectadas"][0]["descricao"])
        self.assertEqual(result, ground_followup(result, self.source, STUDENT))

    def test_structured_education_needs_explicit_status_and_can_show_two_stages(self):
        self.postgraduate()
        self.source["LinkedIn"]["educations"] = [
            {
                "degree": "Doutorado",
                "fieldOfStudy": "Computação",
                "schoolName": "Outra Universidade",
                "start": {"year": 2025},
                "end": {"year": 0},
            },
            {
                "degree": "Curso livre",
                "schoolName": "Instituto de Pós-Graduação",
                "start": {"year": 2023},
                "end": {"year": 2024},
            },
        ]
        self.assertEqual(self.result()["situacao_pos_graduacao"], "Concluída")
        self.assertEqual(len(self.result()["formacoes_detectadas"]), 1)
        self.source["LinkedIn"]["educations"][0]["isCurrent"] = True
        result = self.result()
        self.assertEqual(result["situacao_pos_graduacao"], "Concluída e em andamento")
        self.assertIn(
            "Desde 2025 (em andamento)",
            [item["periodo"] for item in result["formacoes_detectadas"]],
        )

    def test_invented_model_history_and_first_job_year_are_replaced_by_source_records(self):
        self.content["historico_profissional"] = [
            {"cargo": "Diretor inventado", "periodo": "2010 até o presente"}
        ]
        self.content["ano_primeiro_emprego"] = 2010
        result = self.result()
        self.assertEqual(result["historico_profissional"][0]["cargo"], "Analista de sistemas")
        self.assertEqual(result["ano_primeiro_emprego"], 2023)
        self.assertEqual(result["momento_insercao_profissional"], "Até 1 ano após a formação")

    def test_current_education_and_future_roles_cannot_create_active_professional_status(self):
        self.source["LinkedIn"]["fullPositions"] = []
        self.source["LinkedIn"]["educations"] = [{"title": "Doutorando", "isCurrent": True}]
        self.assertEqual(self.response("situacao_profissional"), UNKNOWN)
        self.source["LinkedIn"]["fullPositions"] = [
            {"title": "Analista", "isCurrent": True, "start": {"year": 2099}}
        ]
        self.assertEqual(self.response("situacao_profissional"), UNKNOWN)

    def test_certification_is_not_postgraduate_study_or_council_registration(self):
        self.source["LinkedIn"]["certifications"] = [
            {"name": "MBA em Gestão"},
            {"name": "Palestra no COREN em 2024"},
        ]
        self.answer("pos_graduacao", "Concluída", "/certifications/0/name")
        self.assertEqual(self.response("pos_graduacao"), UNKNOWN)
        self.answer("registro_conselho", "Registro identificado", "/certifications/1/name")
        self.assertEqual(self.response("registro_conselho"), UNKNOWN)
        self.source["LinkedIn"]["certifications"][1]["name"] = "Registro COREN-MA 123456"
        self.answer("registro_conselho", "Registro identificado", "/certifications/1/name")
        self.assertEqual(self.response("registro_conselho"), "Registro identificado")

    def test_council_mentioned_with_a_year_does_not_establish_personal_registration(self):
        self.source["LinkedIn"]["summary"] = "Trabalho no COREN desde 2023."
        self.answer("registro_conselho", "Registro identificado", "/summary")
        self.assertEqual(self.response("registro_conselho"), UNKNOWN)

    def test_validation_is_idempotent_on_saved_answers(self):
        self.answer("modalidade_atuacao", "Empregado", "/fullPositions/0/employmentType")
        first = self.result()
        second = ground_followup(first, self.source, STUDENT)
        self.assertEqual(first, second)

    def test_change_requires_different_roles_and_unambiguous_post_graduation_year(self):
        self.source["LinkedIn"]["fullPositions"].append(
            {"title": "Estagiário", "start": {"year": 2021}, "end": {"year": 2022}}
        )
        paths = [
            f"/fullPositions/{index}/{field}"
            for index in (0, 1)
            for field in ("title", "start/year")
        ]
        paths.append("/fullPositions/1/end/year")
        self.answer("mudanca_apos_formacao", "Mudança documentada", *paths)
        self.assertEqual(self.response("mudanca_apos_formacao"), "Mudança documentada")
        self.source["LinkedIn"]["fullPositions"][0]["start"]["year"] = 2022
        self.answer("mudanca_apos_formacao", "Mudança documentada", *paths)
        self.assertEqual(self.response("mudanca_apos_formacao"), UNKNOWN)

    def test_simultaneous_roles_do_not_establish_a_transition(self):
        self.source["LinkedIn"]["fullPositions"].append(
            {"title": "Professor", "start": {"year": 2021}, "isCurrent": True}
        )
        paths = [
            f"/fullPositions/{index}/{field}"
            for index in (0, 1)
            for field in ("title", "start/year")
        ]
        self.answer("mudanca_apos_formacao", "Mudança documentada", *paths)
        self.assertEqual(self.response("mudanca_apos_formacao"), UNKNOWN)

    def test_sources_and_content_are_not_mutated_and_untrusted_urls_are_not_used(self):
        self.answer("modalidade_atuacao", "Empregado", "/fullPositions/0/employmentType")
        original = copy.deepcopy((self.content, self.source))
        result = ground_followup(
            self.content,
            self.source,
            {**STUDENT, "network_urls": {"LinkedIn": "javascript:alert(1)"}},
        )
        self.assertEqual((self.content, self.source), original)
        self.assertFalse(
            result["respostas_acompanhamento"]["modalidade_atuacao"]["evidencias"][0]["url"]
        )

    def test_direct_save_rechecks_evidence_instead_of_trusting_claimed_verification(self):
        self.answer("modalidade_atuacao", "Empregado", "/fullPositions/0/employmentType")
        grounded = self.result()
        with patch.object(aluno_service, "aluno_repository") as repository:
            repository.upsert_by_name.side_effect = lambda record: record
            saved = aluno_service.save_egresso(
                {
                    "student_name": "Pessoa Teste",
                    "course": STUDENT["course"],
                    "graduation_year": "2022",
                    "extracted_content": grounded,
                    "raw_data": {},
                }
            )
        self.assertEqual(
            saved["extracted_content"]["respostas_acompanhamento"]["modalidade_atuacao"][
                "resposta"
            ],
            UNKNOWN,
        )

    def test_pdf_integrates_facts_without_questions_and_rechecks_evidence(self):
        self.answer("modalidade_atuacao", "Empregado", "/fullPositions/0/employmentType")
        with patch.object(pdf_service, "Paragraph", wraps=pdf_service.Paragraph) as paragraphs:
            pdf, _ = pdf_service.build_egresso_pdf(
                {
                    "student_name": "Pessoa",
                    "graduation_year": "2022",
                    "course": STUDENT["course"],
                    "raw_data": self.source,
                    "extracted_content": self.content,
                }
            )
        text = " ".join(str(call.args[0]) for call in paragraphs.call_args_list)
        self.assertNotIn("Respostas de acompanhamento", text)
        for question, _ in QUESTIONS.values():
            self.assertNotIn(question, text)
        self.assertIn("O LinkedIn registra atuação atual como Analista de sistemas", text)
        self.assertIn("Registro profissional", text)
        self.assertIn("conselho profissional", text)
        self.assertIn("CLT", text)
        self.assertTrue(pdf.startswith(b"%PDF"))

    def test_prompt_excludes_subjective_questions_and_includes_verifiable_contract(self):
        prompt = build_analysis_prompt(STUDENT, self.source)
        self.assertIn("Não responda perguntas de satisfação", prompt)
        self.assertIn("VALOR INTEIRO", prompt)
        self.assertIn("A falta de data final não prova andamento", prompt)


if __name__ == "__main__":
    unittest.main()
