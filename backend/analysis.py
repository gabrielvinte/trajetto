import json
from copy import deepcopy
from datetime import UTC, datetime
from string import Template
from typing import Any

from jsonschema import Draft202012Validator

from backend.errors import AnalysisValidationError
from backend.followup import FOLLOWUP_SCHEMA, empty_answers
from backend.utils.linkedin import current_positions, merge_certification_titles, profile_titles
from backend.utils.normalization import extract_years, fold_text, normalize_text
from config import BASE_DIR

PROFESSIONAL_ACTIVITY = "Atuação profissional identificada"
PROFESSIONAL_UNEMPLOYED = "Desemprego informado"
PROFESSIONAL_UNKNOWN = "Situação não identificada"
CURRENT_STATUS_VALUES = [PROFESSIONAL_ACTIVITY, PROFESSIONAL_UNEMPLOYED, PROFESSIONAL_UNKNOWN]
ACADEMIC_CONTINUITY_VALUES = ["Identificada", "Não identificada"]

ANALYSIS_JSON_SCHEMA = {
    "name": "trajetto_analise_egresso",
    "strict": True,
    "schema": {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "nome": {"type": "string"},
            "respostas_acompanhamento": FOLLOWUP_SCHEMA,
            "cargo_atual": {"type": "string"},
            "empresa_atual": {"type": "string"},
            "localizacao": {"type": "string"},
            "area_atuacao": {"type": "string"},
            "situacao_profissional_atual": {"type": "string"},
            "tipo_organizacao_atual": {"type": "string"},
            "atuacao_atual_relacao_formacao": {"type": "string"},
            "formacao": {"type": "string"},
            "formacoes_detectadas": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "instituicao": {"type": "string"},
                        "curso": {"type": "string"},
                        "periodo": {"type": "string"},
                        "duracao_aproximada": {"type": "string"},
                        "descricao": {"type": "string"},
                    },
                    "required": [
                        "instituicao",
                        "curso",
                        "periodo",
                        "duracao_aproximada",
                        "descricao",
                    ],
                },
            },
            "historico_profissional": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "cargo": {"type": "string"},
                        "empresa": {"type": "string"},
                        "periodo": {"type": "string"},
                        "duracao_aproximada": {"type": "string"},
                        "descricao": {"type": "string"},
                    },
                    "required": ["cargo", "empresa", "periodo", "duracao_aproximada", "descricao"],
                },
            },
            "certificacoes": {"type": "array", "items": {"type": "string"}},
            "primeiro_emprego": {"type": "string"},
            "ano_primeiro_emprego": {"type": "integer"},
            "regime_trabalho": {"type": "string"},
            "redes_analisadas": {"type": "array", "items": {"type": "string"}},
            "classificacao_relacao_formacao": {"type": "string"},
            "resumo_trajetoria": {"type": "string"},
            "insercao_profissional": {"type": "string"},
            "relacao_graduacao_mercado": {"type": "string"},
            "continuidade_formativa": {"type": "string"},
            "situacao_continuidade_academica": {
                "type": "string",
                "enum": ACADEMIC_CONTINUITY_VALUES,
            },
            "evidencias_relacao_formacao": {"type": "array", "items": {"type": "string"}},
            "conclusao_institucional": {"type": "string"},
            "limitacoes": {"type": "array", "items": {"type": "string"}},
            "evidencias": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "fonte": {"type": "string"},
                        "campo": {"type": "string"},
                        "descricao": {"type": "string"},
                    },
                    "required": ["fonte", "campo", "descricao"],
                },
            },
        },
        "required": [
            "nome",
            "respostas_acompanhamento",
            "cargo_atual",
            "empresa_atual",
            "localizacao",
            "area_atuacao",
            "situacao_profissional_atual",
            "tipo_organizacao_atual",
            "atuacao_atual_relacao_formacao",
            "formacao",
            "formacoes_detectadas",
            "historico_profissional",
            "certificacoes",
            "primeiro_emprego",
            "ano_primeiro_emprego",
            "regime_trabalho",
            "redes_analisadas",
            "classificacao_relacao_formacao",
            "resumo_trajetoria",
            "insercao_profissional",
            "relacao_graduacao_mercado",
            "continuidade_formativa",
            "situacao_continuidade_academica",
            "evidencias_relacao_formacao",
            "conclusao_institucional",
            "limitacoes",
            "evidencias",
        ],
    },
}


RELATION_VALUES = ["Direta", "Parcial", "Indireta", "Não identificada"]
CURRENT_RELATION_VALUES = [
    "Relacionada",
    "Parcialmente relacionada",
    "Não relacionada",
    "Não identificada",
]
# Relatórios salvos antes da consolidação das categorias continuam legíveis.
_STATUS_BY_LABEL = {
    **{fold_text(label): label for label in CURRENT_STATUS_VALUES},
    "vinculo profissional atual identificado": PROFESSIONAL_ACTIVITY,
    "atuacao autonoma/empreendedora identificada": PROFESSIONAL_ACTIVITY,
    "atuacao autonoma ou empreendedora": PROFESSIONAL_ACTIVITY,
    "desemprego declarado": PROFESSIONAL_UNEMPLOYED,
    "desempregado": PROFESSIONAL_UNEMPLOYED,
    "desempregada": PROFESSIONAL_UNEMPLOYED,
}
ORGANIZATION_VALUES = [
    "Pública",
    "Privada",
    "Capital misto",
    "ONG",
    "Sindicato",
    "Cooperativa",
    "Fundação",
    "Outro",
    "Não identificada",
]


def _first_job_year(analysis: dict[str, Any]) -> int | None:
    explicit = analysis.get("ano_primeiro_emprego")
    if explicit not in (None, "", 0, "0"):
        try:
            return int(explicit)
        except (TypeError, ValueError):
            pass

    years: list[int] = []
    for item in analysis.get("historico_profissional") or []:
        if isinstance(item, dict):
            years.extend(extract_years(item.get("periodo")))
    return min(years) if years else None


def _graduation_year(value: Any) -> int | None:
    years = extract_years(value)
    return years[-1] if years else None


def _insertion_context(first_year: int | None, graduation_year: int | None) -> dict[str, Any]:
    if first_year is None or graduation_year is None:
        return {
            "ano_primeiro_emprego_calculado": first_year,
            "momento_insercao_profissional": "Não identificado",
        }

    if first_year < graduation_year:
        label = "Antes ou durante a graduação"
    elif first_year == graduation_year:
        label = "No ano de formação"
    elif first_year == graduation_year + 1:
        label = "Até 1 ano após a formação"
    else:
        label = "Mais de 1 ano após a formação"

    return {
        "ano_primeiro_emprego_calculado": first_year,
        "momento_insercao_profissional": label,
    }


def _validated(value: Any, allowed: list[str], fallback: str) -> str:
    text = str(value or "").strip()
    return text if text in allowed else fallback


def normalize_followup(content: dict[str, Any]) -> dict[str, Any]:
    if not content:
        return {}
    original_status = fold_text(content.get("situacao_profissional_atual"))
    status = _STATUS_BY_LABEL.get(original_status, PROFESSIONAL_UNKNOWN)
    return {
        **content,
        "situacao_profissional_atual": status,
        "atuacao_atual_relacao_formacao": _validated(
            content.get("atuacao_atual_relacao_formacao")
            if status == PROFESSIONAL_ACTIVITY
            else None,
            CURRENT_RELATION_VALUES,
            "Não identificada",
        ),
        "situacao_continuidade_academica": _validated(
            content.get("situacao_continuidade_academica"),
            ACADEMIC_CONTINUITY_VALUES,
            "Não identificada",
        ),
    }


def enrich_career_analysis(
    analysis: dict[str, Any],
    student_info: dict[str, Any],
) -> dict[str, Any]:
    """Normaliza os indicadores institucionais sem criar score ou causalidade artificial."""
    result = normalize_followup(analysis)

    first_year = _first_job_year(result)
    grad_year = _graduation_year(student_info.get("graduation_year"))

    result.update(_insertion_context(first_year, grad_year))
    result["curso_institucional"] = student_info.get("course") or None
    result["ano_formacao_institucional"] = grad_year or student_info.get("graduation_year") or None

    if student_info.get("course"):
        result["formacao"] = str(student_info.get("course")).strip() or result.get("formacao")

    result["classificacao_relacao_formacao"] = _validated(
        result.get("classificacao_relacao_formacao"), RELATION_VALUES, "Não identificada"
    )
    result["tipo_organizacao_atual"] = _validated(
        result.get("tipo_organizacao_atual"), ORGANIZATION_VALUES, "Não identificada"
    )

    return result


INSERTION_VALUES = [
    "Antes ou durante a graduação",
    "No ano de formação",
    "Até 1 ano após a formação",
    "Mais de 1 ano após a formação",
    "Não identificado",
]

_PROMPT = Template((BASE_DIR / "backend/prompts/analysis.txt").read_text(encoding="utf-8"))
_VALIDATOR = Draft202012Validator(ANALYSIS_JSON_SCHEMA["schema"])
_QUESTION_VALIDATORS = {
    key: Draft202012Validator(schema) for key, schema in FOLLOWUP_SCHEMA["properties"].items()
}


def build_analysis_prompt(student_info: dict[str, Any], source_data: dict[str, Any]) -> str:
    return _PROMPT.substitute(
        analysis_date=datetime.now(UTC).date().isoformat(),
        **{
            key: student_info.get(key) or ""
            for key in ("name", "email", "course", "graduation_year")
        },
        source_names=", ".join(source_data) or "Nenhuma",
        linkedin_current_json=json.dumps(
            current_positions(source_data.get("LinkedIn")),
            ensure_ascii=False,
            separators=(",", ":"),
        ),
        sources_json=json.dumps(source_data, ensure_ascii=False, separators=(",", ":")),
        schema=json.dumps(
            ANALYSIS_JSON_SCHEMA["schema"], ensure_ascii=False, separators=(",", ":")
        ),
    ).strip()


def _normalize(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _normalize(item) for key, item in value.items()}
    if isinstance(value, list):
        result = []
        for item in value:
            normalized = _normalize(item)
            if normalized is not None and normalized not in result:
                result.append(normalized)
        return result
    return normalize_text(value) if isinstance(value, str) else value


def _prepare_agent_result(result: Any) -> tuple[Any, int]:
    """Aceita ausência explícita de dados sem transformar um erro em evidência."""
    if not isinstance(result, dict):
        return result, 0
    prepared = deepcopy(result)
    # O backend recalcula estes dois resultados em ground_followup. Webhooks
    # anteriores podem omiti-los; os padrões abaixo são abstenções, nunca fatos.
    prepared.setdefault("situacao_continuidade_academica", "Não identificada")
    prepared.setdefault("evidencias_relacao_formacao", [])

    def normalize_nulls(value: Any, schema: dict[str, Any]) -> Any:
        if (
            schema.get("enum") == ACADEMIC_CONTINUITY_VALUES
            and isinstance(value, str)
            and fold_text(value) in {"", "nao identificado", "nao informado", "nao informada"}
        ):
            return "Não identificada"
        if value is None:
            expected = schema.get("type")
            if expected == "string":
                return (
                    "Não identificada" if schema.get("enum") == ACADEMIC_CONTINUITY_VALUES else ""
                )
            if expected == "array":
                return []
        if isinstance(value, dict):
            return {
                key: normalize_nulls(item, schema.get("properties", {}).get(key, {}))
                for key, item in value.items()
            }
        if isinstance(value, list):
            return [normalize_nulls(item, schema.get("items", {})) for item in value]
        return value

    # Campos existentes continuam obrigatórios. null é apenas ausência explícita,
    # não autorização para corrigir tipos arbitrários ou inventar campos.
    for key, schema in ANALYSIS_JSON_SCHEMA["schema"]["properties"].items():
        if key in prepared and key != "respostas_acompanhamento":
            prepared[key] = normalize_nulls(prepared[key], schema)
    if "ano_primeiro_emprego" in prepared and prepared["ano_primeiro_emprego"] is None:
        prepared["ano_primeiro_emprego"] = 0

    supplied = prepared.get("respostas_acompanhamento")
    supplied = supplied if isinstance(supplied, dict) else {}
    answers = empty_answers()
    rejected = 0
    for key, validator in _QUESTION_VALIDATORS.items():
        item = supplied.get(key)
        if isinstance(item, dict):
            # Comentários e URLs opcionais do modelo não são usados como dados.
            candidate = {name: item[name] for name in ("resposta", "evidencias") if name in item}
            if candidate.get("resposta") in (None, "", "Não identificada", "Não informado"):
                rejected += 1
                continue
            if validator.is_valid(candidate):
                answers[key] = candidate
                continue
        rejected += 1
    prepared["respostas_acompanhamento"] = answers
    return prepared, rejected


def _schema_failure(error) -> AnalysisValidationError:
    schema = ANALYSIS_JSON_SCHEMA["schema"]
    path = []
    for part in error.absolute_path:
        if isinstance(part, int) and schema.get("type") == "array":
            path.append(str(part))
            schema = schema["items"]
        elif part in schema.get("properties", {}):
            path.append(part)
            schema = schema["properties"][part]
        else:
            path.append("campo_nao_previsto")
            break
    missing = tuple(
        key
        for key in schema.get("required", [])
        if isinstance(error.instance, dict) and key not in error.instance
    )
    return AnalysisValidationError(".".join(path) or "raiz", error.validator, missing)


def validate_analysis(result: Any) -> dict[str, Any]:
    prepared, rejected = _prepare_agent_result(result)
    error = next(_VALIDATOR.iter_errors(prepared), None)
    if error is not None:
        raise _schema_failure(error)
    normalized = _normalize(prepared)
    if rejected:
        warning = (
            f"O agente omitiu ou retornou formato inválido em {rejected} "
            f"{'pergunta' if rejected == 1 else 'perguntas'} de "
            "acompanhamento. Respostas sem evidência válida não foram presumidas."
        )
        normalized["limitacoes"] = [*(normalized.get("limitacoes") or [])[:4], warning]
    # O agente usa zero para ano desconhecido; internamente isso permite inferir o ano pelo histórico.
    if normalized["ano_primeiro_emprego"] == 0:
        normalized["ano_primeiro_emprego"] = None
    return normalized


def _unique_titles(values: list[Any]) -> list[str]:
    titles = []
    seen = set()
    for value in values:
        if not isinstance(value, str):
            continue
        title = normalize_text(value)
        if title and title.casefold() not in seen:
            titles.append(title)
            seen.add(title.casefold())
    return titles


def preserve_certifications(result: dict[str, Any], source_data: dict[str, Any]) -> dict[str, Any]:
    linkedin = source_data.get("LinkedIn") or {}
    collected = profile_titles(
        linkedin,
        {
            "certifications",
            "certificacoes",
            "licensesandcertifications",
            "licenses_and_certifications",
        },
        ("name", "certificationName"),
    )
    output = dict(result)
    output["certificacoes"] = merge_certification_titles(
        result.get("certificacoes") or [], linkedin
    )
    if collected:
        output["redes_analisadas"] = list(
            dict.fromkeys([*(result.get("redes_analisadas") or []), "LinkedIn"])
        )
    if isinstance(linkedin, dict):
        metadata = linkedin.get("_trajetto_integracao") or {}
        certificate_state = metadata.get("certificacoes") if isinstance(metadata, dict) else None
        status = certificate_state.get("status") if isinstance(certificate_state, dict) else None
        if status == "indisponivel":
            warning = (
                "Não foi possível consultar a seção de certificações do LinkedIn nesta análise."
            )
            output["limitacoes"] = list(
                dict.fromkeys([warning, *(result.get("limitacoes") or [])])
            )[:5]
    return output


def _role_key(title: Any, company: Any) -> tuple[str, str]:
    return fold_text(title), fold_text(company)


def preserve_linkedin_evidence(
    result: dict[str, Any], source_data: dict[str, Any]
) -> dict[str, Any]:
    linkedin = source_data.get("LinkedIn")
    output = preserve_certifications(result, source_data)
    courses = profile_titles(
        linkedin, {"courses", "cursos_complementares"}, ("name", "courseName", "title")
    )
    if isinstance(linkedin, dict) and linkedin:
        output["cursos_complementares"] = _unique_titles(courses)
    active_roles = current_positions(linkedin)
    if courses or active_roles:
        output["redes_analisadas"] = list(
            dict.fromkeys([*(output.get("redes_analisadas") or []), "LinkedIn"])
        )
    if not active_roles:
        return output

    model_role = _role_key(result.get("cargo_atual"), result.get("empresa_atual"))
    selected = next(
        (item for item in active_roles if _role_key(item["cargo"], item["empresa"]) == model_role),
        active_roles[0],
    )
    if _role_key(selected["cargo"], selected["empresa"]) != model_role:
        output["atuacao_atual_relacao_formacao"] = "Não identificada"

    output["situacao_profissional_atual"] = PROFESSIONAL_ACTIVITY
    output["cargo_atual"] = selected["cargo"]
    output["empresa_atual"] = selected["empresa"]
    if (
        _STATUS_BY_LABEL.get(fold_text(result.get("situacao_profissional_atual")))
        != PROFESSIONAL_ACTIVITY
    ):
        company = f" em {selected['empresa']}" if selected["empresa"] else ""
        output["insercao_profissional"] = (
            f"O LinkedIn registra atuação atual como {selected['cargo']}{company} "
            f"({selected['periodo']})."
        )

    history = list(output.get("historico_profissional") or [])
    for position in reversed(active_roles):
        key = _role_key(position["cargo"], position["empresa"])
        matching = next(
            (
                item
                for item in history
                if isinstance(item, dict)
                and _role_key(item.get("cargo"), item.get("empresa")) == key
                and (
                    any(
                        term in fold_text(item.get("periodo"))
                        for term in ("presente", "atual", "present")
                    )
                    or (extract_years(item.get("periodo")) == extract_years(position["periodo"]))
                )
            ),
            None,
        )
        if matching is not None:
            history.remove(matching)
        history.insert(
            0,
            {
                **(matching or {"duracao_aproximada": "", "descricao": ""}),
                **{field: position[field] for field in ("cargo", "empresa", "periodo")},
            },
        )
    output["historico_profissional"] = history
    evidence = list(output.get("evidencias") or [])
    for position in active_roles:
        company = f" em {position['empresa']}" if position["empresa"] else ""
        item = {
            "fonte": "LinkedIn",
            "campo": position["campo"],
            "descricao": f"{position['cargo']}{company} ({position['periodo']}).",
        }
        if item not in evidence:
            evidence.append(item)
    output["evidencias"] = evidence
    return output
