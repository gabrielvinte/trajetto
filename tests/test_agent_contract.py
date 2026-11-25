import copy
import io
import logging
import unittest
from unittest.mock import patch

from fixtures import ANALYSIS, SOURCES, STUDENT, response

from backend.analysis import validate_analysis
from backend.errors import AnalysisValidationError, analysis_error
from backend.followup import UNKNOWN, ground_followup
from backend.jobs import analysis_worker
from backend.runtime_security import SafeDiagnosticFilter
from backend.services.agent_service import _parse_agent_response


class AgentContractCompatibilityTests(unittest.TestCase):
    def test_real_webhook_omission_of_backend_derived_fields_does_not_abort(self):
        value = copy.deepcopy(ANALYSIS)
        del value["situacao_continuidade_academica"]
        del value["evidencias_relacao_formacao"]
        parsed = _parse_agent_response(response({"resposta": value}))
        self.assertEqual(parsed["situacao_continuidade_academica"], "Não identificada")
        self.assertEqual(parsed["evidencias_relacao_formacao"], [])
        final = ground_followup(parsed, SOURCES, STUDENT)
        self.assertEqual(final["situacao_continuidade_academica"], "Não identificada")
        self.assertEqual(final["evidencias_relacao_formacao"], [])
        self.assertNotIn("situacao_continuidade_academica", value)

    def test_legacy_response_does_not_abort_and_missing_answers_remain_unknown(self):
        legacy = copy.deepcopy(ANALYSIS)
        del legacy["respostas_acompanhamento"]
        original = copy.deepcopy(legacy)
        result = _parse_agent_response(response({"resposta": legacy}))
        self.assertEqual(legacy, original)
        self.assertTrue(
            all(item["resposta"] == UNKNOWN for item in result["respostas_acompanhamento"].values())
        )
        self.assertIn("10 perguntas", result["limitacoes"][-1])
        final = ground_followup(result, SOURCES, STUDENT)
        self.assertEqual(final["situacao_profissional_atual"], "Atuação profissional identificada")
        self.assertEqual(
            final["respostas_acompanhamento"]["contribuicao_contratacao"]["resposta"], UNKNOWN
        )

    def test_one_bad_question_does_not_discard_other_well_formed_answers(self):
        value = copy.deepcopy(ANALYSIS)
        valid = {
            "resposta": "Registro identificado",
            "evidencias": [
                {"fonte": "LinkedIn", "campo": "/summary", "trecho": "Registro COREN-MA 123456"}
            ],
        }
        value["respostas_acompanhamento"]["registro_conselho"] = valid
        value["respostas_acompanhamento"]["pos_graduacao"] = {
            "resposta": "Já cursou",
            "evidencias": "privado",
        }
        result = validate_analysis(value)
        self.assertEqual(result["respostas_acompanhamento"]["registro_conselho"], valid)
        self.assertEqual(
            result["respostas_acompanhamento"]["pos_graduacao"],
            {"resposta": UNKNOWN, "evidencias": []},
        )
        self.assertIn("1 pergunta", result["limitacoes"][-1])

    def test_null_values_are_absence_and_do_not_create_affirmative_answers(self):
        value = copy.deepcopy(ANALYSIS)
        value.update(
            cargo_atual=None,
            historico_profissional=None,
            certificacoes=None,
            ano_primeiro_emprego=None,
            situacao_continuidade_academica=None,
        )
        value["formacoes_detectadas"] = [
            {
                "instituicao": None,
                "curso": None,
                "periodo": None,
                "duracao_aproximada": None,
                "descricao": None,
            }
        ]
        result = validate_analysis(value)
        self.assertIsNone(result["cargo_atual"])
        self.assertEqual(result["historico_profissional"], [])
        self.assertEqual(result["certificacoes"], [])
        self.assertIsNone(result["ano_primeiro_emprego"])
        self.assertEqual(result["situacao_continuidade_academica"], "Não identificada")
        self.assertIsNone(value["historico_profissional"])

    def test_invalid_evidence_shape_is_not_repaired_into_a_positive_answer(self):
        for item in [
            {
                "resposta": "Sim",
                "evidencias": [{"fonte": "LinkedIn", "campo": "summary", "trecho": "Declaração"}],
            },
            {"resposta": "Sim", "evidencias": [{"fonte": "LinkedIn", "campo": "/summary"}]},
            {"resposta": "Sim", "evidencias": None},
        ]:
            with self.subTest(item=item):
                value = copy.deepcopy(ANALYSIS)
                value["respostas_acompanhamento"]["contribuicao_contratacao"] = item
                result = validate_analysis(value)
                self.assertEqual(
                    result["respostas_acompanhamento"]["contribuicao_contratacao"],
                    {"resposta": UNKNOWN, "evidencias": []},
                )

    def test_well_formed_but_fabricated_citation_still_fails_grounding(self):
        value = copy.deepcopy(ANALYSIS)
        value["respostas_acompanhamento"]["registro_conselho"] = {
            "resposta": "Registro identificado",
            "evidencias": [
                {"fonte": "LinkedIn", "campo": "/not-real", "trecho": "Registro COREN-MA 123456"}
            ],
        }
        result = ground_followup(validate_analysis(value), SOURCES, STUDENT)
        self.assertEqual(
            result["respostas_acompanhamento"]["registro_conselho"]["resposta"], UNKNOWN
        )

    def test_core_contract_errors_still_fail_with_safe_field_and_rule(self):
        value = copy.deepcopy(ANALYSIS)
        value["historico_profissional"][0]["cargo"] = {
            "person@example.org": "private-provider-secret"
        }
        with self.assertRaises(AnalysisValidationError) as caught:
            validate_analysis(value)
        self.assertEqual(caught.exception.field, "historico_profissional.0.cargo")
        self.assertEqual(caught.exception.rule, "type")
        self.assertIn("historico_profissional.0.cargo", analysis_error(caught.exception))
        self.assertNotIn("person@example.org", str(caught.exception))
        self.assertNotIn("private-provider-secret", str(caught.exception))
        with self.assertRaises(AnalysisValidationError) as missing:
            validate_analysis({"nome": "Pessoa fictícia"})
        self.assertIn("historico_profissional", missing.exception.missing_fields)

    def test_worker_records_safe_schema_diagnostic_and_exposes_useful_failure(self):
        value = copy.deepcopy(ANALYSIS)
        value["historico_profissional"] = "private-provider-secret"
        try:
            validate_analysis(value)
        except AnalysisValidationError as error:
            failure = error
        output = io.StringIO()
        handler = logging.StreamHandler(output)
        logger = logging.Logger("schema-diagnostic-test")
        logger.addHandler(handler)
        logger.addFilter(SafeDiagnosticFilter())
        with (
            patch.object(analysis_worker, "run_analysis", side_effect=failure),
            patch.object(analysis_worker, "_set") as update,
            patch.object(analysis_worker, "logger", logger),
        ):
            analysis_worker._run_background("synthetic-id", STUDENT)
        logged = output.getvalue()
        self.assertIn("campo=historico_profissional", logged)
        self.assertIn("regra=type", logged)
        self.assertNotIn("private-provider-secret", logged)
        self.assertEqual(update.call_args.kwargs["status"], "failed")
        self.assertIn("historico_profissional", update.call_args.kwargs["error"])


if __name__ == "__main__":
    unittest.main()
