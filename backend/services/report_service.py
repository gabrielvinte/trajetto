from collections import Counter, defaultdict
from datetime import UTC, datetime
from typing import Any

from backend.analysis import (
    CURRENT_RELATION_VALUES,
    CURRENT_STATUS_VALUES,
    INSERTION_VALUES,
    ORGANIZATION_VALUES,
    PROFESSIONAL_UNKNOWN,
    RELATION_VALUES,
)
from backend.services.aluno_service import (
    EMPLOYMENT_LABELS,
    dataset,
    filter_options,
    filter_students,
)


def _content(student: dict[str, Any]) -> dict[str, Any]:
    return student.get("extracted_content") or {}


def _top(counter: Counter, key_name: str, limit: int = 12) -> list[dict[str, Any]]:
    return [{key_name: name, "count": count} for name, count in counter.most_common(limit) if name]


def _ordered(counter: Counter, order: list[str], key_name: str) -> list[dict[str, Any]]:
    return [
        {key_name: label, "count": counter.get(label, 0)}
        for label in order
        if counter.get(label, 0) > 0
    ]


def _value(content: dict[str, Any], key: str, allowed: list[str], fallback: str) -> str:
    value = str(content.get(key) or "").strip()
    return value if value in allowed else fallback


def _percentage(value: int, total: int) -> float:
    return round((value / total) * 100, 1) if total else 0.0


def build_report(*, course: str = "", year: str = "") -> dict[str, Any]:
    source = dataset()
    all_students = source["records"]
    students = filter_students(all_students, course=course, year=year)
    total = len(students)
    employment = Counter({key: 0 for key in EMPLOYMENT_LABELS})
    course_totals = defaultdict(lambda: Counter({key: 0 for key in EMPLOYMENT_LABELS}))

    areas = Counter()
    empresas = Counter()
    cursos = Counter()
    anos = Counter()
    relacoes = Counter()
    momentos_insercao = Counter()
    situacoes_profissionais = Counter()
    tipos_organizacao = Counter()
    atuacao_atual_formacao = Counter()

    for student in students:
        content = _content(student)
        curso = student.get("course") or "Não informado"
        ano = str(student.get("graduation_year") or "Não informado")
        area = content.get("area_atuacao") or "Não especificada"
        empresa = content.get("empresa_atual") or ""
        relation = _value(
            content, "classificacao_relacao_formacao", RELATION_VALUES, "Não identificada"
        )
        insertion = _value(
            content, "momento_insercao_profissional", INSERTION_VALUES, "Não identificado"
        )
        current_status = _value(
            content, "situacao_profissional_atual", CURRENT_STATUS_VALUES, PROFESSIONAL_UNKNOWN
        )
        org_type = _value(
            content, "tipo_organizacao_atual", ORGANIZATION_VALUES, "Não identificada"
        )
        current_relation = _value(
            content, "atuacao_atual_relacao_formacao", CURRENT_RELATION_VALUES, "Não identificada"
        )

        cursos[curso] += 1
        anos[ano] += 1
        areas[area] += 1
        relacoes[relation] += 1
        momentos_insercao[insertion] += 1
        situacoes_profissionais[current_status] += 1
        tipos_organizacao[org_type] += 1
        atuacao_atual_formacao[current_relation] += 1

        if empresa:
            empresas[str(empresa).strip()] += 1

        status = student["employment_status"]
        employment[status] += 1
        course_totals[curso][status] += 1
        course_totals[curso]["total"] += 1
        if content.get("situacao_continuidade_academica") == "Identificada":
            course_totals[curso]["continuidade_academica_identificada"] += 1
        if current_relation in {"Relacionada", "Parcialmente relacionada"}:
            course_totals[curso]["atuacao_relacionada_formacao"] += 1

    direct = relacoes.get("Direta", 0)
    partial = relacoes.get("Parcial", 0)
    related = direct + partial

    profissionais_identificados = employment["employed"]
    known = profissionais_identificados + employment["unemployed"]
    by_course = []
    for course_name, counts in sorted(course_totals.items(), key=lambda item: item[0].casefold()):
        known_course = counts["employed"] + counts["unemployed"]
        by_course.append(
            {
                "course": course_name,
                **dict(counts),
                "continuidade_academica_identificada": counts[
                    "continuidade_academica_identificada"
                ],
                "atuacao_relacionada_formacao": counts["atuacao_relacionada_formacao"],
                "known_status_count": known_course,
                "employment_rate": _percentage(counts["employed"], known_course)
                if known_course
                else None,
                "coverage_rate": _percentage(known_course, counts["total"]),
            }
        )

    report = {
        "success": True,
        "generated_at": datetime.now(UTC).isoformat(),
        "total_base": len(all_students),
        "employment": dict(employment),
        "known_status_count": known,
        "employment_rate": _percentage(profissionais_identificados, known) if known else None,
        "coverage_rate": _percentage(known, total),
        "by_course": by_course,
        **filter_options(all_students),
        "filters": {"course": course, "year": year},
        "storage_status": source["storage_status"],
        "warning": source["warning"],
        "methodology": (
            "A proporção de atuação entre situações conhecidas considera os registros com atuação "
            "profissional identificada ou desemprego informado. A cobertura indica a parcela do "
            "recorte com situação profissional conhecida."
        ),
        "total_egressos": total,
        "total_alunos": total,
        "atuacao_profissional_identificada": profissionais_identificados,
        "continuidade_academica_identificada": sum(
            item["continuidade_academica_identificada"] for item in by_course
        ),
        "percentual_atuacao_profissional": _percentage(profissionais_identificados, total),
        "relacao_direta": direct,
        "percentual_relacao_direta": _percentage(direct, total),
        "relacao_parcial": partial,
        "percentual_relacao_parcial": _percentage(partial, total),
        "trajetorias_relacionadas": related,
        "percentual_trajetorias_relacionadas": _percentage(related, total),
        "areas": _top(areas, "area"),
        "empresas": _top(empresas, "empresa", 10),
        "cursos": _top(cursos, "curso"),
        "anos": [{"ano": key, "count": value} for key, value in sorted(anos.items())],
        "relacao_formacao": _ordered(relacoes, RELATION_VALUES, "categoria"),
        "momentos_insercao": _ordered(momentos_insercao, INSERTION_VALUES, "momento"),
        "situacoes_profissionais": _ordered(
            situacoes_profissionais, CURRENT_STATUS_VALUES, "situacao"
        ),
        "tipos_organizacao": _ordered(tipos_organizacao, ORGANIZATION_VALUES, "tipo"),
        "atuacao_atual_formacao": _ordered(
            atuacao_atual_formacao, CURRENT_RELATION_VALUES, "situacao"
        ),
        "tabela": [],
    }
    report["resumo_executivo"] = _executive_summary(report)
    return report


def _executive_summary(report: dict[str, Any]) -> str:
    total = report.get("total_egressos", 0)
    if total == 0:
        return "Ainda não há análises salvas para compor o panorama institucional."

    return (
        f"A seleção reúne {total} egressos. "
        f"Foi identificada atuação profissional atual em {report.get('percentual_atuacao_profissional', 0)}% dos registros. "
        f"Em {report.get('percentual_trajetorias_relacionadas', 0)}% da base, a relação entre a graduação do CEST e a trajetória profissional foi classificada como direta ou parcial."
    )
