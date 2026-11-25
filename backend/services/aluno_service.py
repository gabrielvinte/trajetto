import math
from typing import Any

from backend.analysis import (
    PROFESSIONAL_ACTIVITY,
    PROFESSIONAL_UNEMPLOYED,
    PROFESSIONAL_UNKNOWN,
    enrich_career_analysis,
    normalize_followup,
)
from backend.followup import followup_summary, ground_followup
from backend.repositories.aluno_repository import SUMMARY_CONTENT_FIELDS, aluno_repository
from backend.utils.normalization import fold_text
from backend.validation import validate_saved_record


def list_egressos() -> list[dict[str, Any]]:
    return aluno_repository.list_all()


EMPLOYMENT_LABELS = {
    "employed": PROFESSIONAL_ACTIVITY,
    "unemployed": PROFESSIONAL_UNEMPLOYED,
    "unknown": PROFESSIONAL_UNKNOWN,
}
_EMPLOYMENT_CODES = {label: code for code, label in EMPLOYMENT_LABELS.items()}


def student_summary(student: dict[str, Any]) -> dict[str, Any]:
    original = student.get("extracted_content")
    content = normalize_followup(original) if isinstance(original, dict) else {}
    status = _EMPLOYMENT_CODES.get(content.get("situacao_profissional_atual"), "unknown")
    return {
        **{
            key: student.get(key)
            for key in (
                "id",
                "student_name",
                "student_email",
                "course",
                "graduation_year",
                "saved_at",
                "updated_at",
            )
        },
        "extracted_content": {
            key: content.get(key) for key in SUMMARY_CONTENT_FIELDS if key in content
        },
        "employment_status": status,
        "employment_label": EMPLOYMENT_LABELS[status],
    }


def dataset() -> dict[str, Any]:
    data = aluno_repository.dataset()
    return {**data, "records": [student_summary(record) for record in data["records"]]}


def filter_students(
    records: list[dict[str, Any]],
    *,
    q: str = "",
    course: str = "",
    year: str = "",
    employment: str = "",
    relation: str = "",
) -> list[dict[str, Any]]:
    term = fold_text(q)
    filtered = []
    for student in records:
        content = student.get("extracted_content") or {}
        if course and str(student.get("course") or "Não informado") != course:
            continue
        if year and str(student.get("graduation_year") or "Não informado") != year:
            continue
        if employment and student.get("employment_status") != employment:
            continue
        current_relation = str(content.get("classificacao_relacao_formacao") or "Não avaliada")
        if relation and current_relation != relation:
            continue
        searchable = " ".join(
            str(value or "")
            for value in (
                student.get("student_name"),
                student.get("student_email"),
                student.get("course"),
                student.get("graduation_year"),
                content.get("cargo_atual"),
                content.get("empresa_atual"),
                content.get("area_atuacao"),
                student.get("employment_label"),
                current_relation,
            )
        )
        if term and term not in fold_text(searchable):
            continue
        filtered.append(student)
    return filtered


def filter_options(records: list[dict[str, Any]]) -> dict[str, list[str]]:
    return {
        "courses": sorted(
            {str(item.get("course") or "Não informado") for item in records}, key=fold_text
        ),
        "years": sorted(
            {str(item.get("graduation_year") or "Não informado") for item in records}, reverse=True
        ),
    }


def list_egressos_page(*, page: int = 1, page_size: int = 25, **filters: str) -> dict[str, Any]:
    if page < 1 or page_size < 1 or page_size > 100:
        raise ValueError("Escolha uma página válida e entre 1 e 100 registros por página.")
    if filters.get("employment") and filters["employment"] not in EMPLOYMENT_LABELS:
        raise ValueError("Escolha uma situação profissional válida.")
    source = dataset()
    records = source["records"]
    filtered = filter_students(records, **filters)
    total = len(filtered)
    total_pages = max(1, math.ceil(total / page_size))
    page = min(page, total_pages)
    start = (page - 1) * page_size
    return {
        "success": True,
        "students": filtered[start : start + page_size],
        "total": total,
        "total_base": len(records),
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
        **filter_options(records),
        "storage_status": source["storage_status"],
        "warning": source["warning"],
    }


def get_egresso(record_id: str) -> dict[str, Any] | None:
    record = aluno_repository.get_by_id(record_id)
    if record and isinstance(record.get("extracted_content"), dict):
        content = normalize_followup(record["extracted_content"])
        if content.get("respostas_acompanhamento"):
            content = ground_followup(content, record.get("raw_data") or {}, record)
        elif content:
            content["conclusao_institucional"] = followup_summary(content)
        if content:
            content["curso_institucional"] = content.get("curso_institucional") or record.get(
                "course"
            )
            content["ano_formacao_institucional"] = content.get(
                "ano_formacao_institucional"
            ) or record.get("graduation_year")
        return {**record, "extracted_content": content}
    return record


def save_egresso(data: dict[str, Any]) -> dict[str, Any]:
    validate_saved_record(data)
    name = (data.get("student_name") or data.get("name") or "").strip()
    if not name:
        raise ValueError("Nome do egresso é obrigatório")

    content = data.get("extracted_content") or {}
    student_info = {
        "name": name,
        "email": data.get("student_email", ""),
        "graduation_year": data.get("graduation_year", ""),
        "course": data.get("course", ""),
    }
    if content:
        content = enrich_career_analysis(content, student_info)
        if content.get("respostas_acompanhamento"):
            content = ground_followup(
                content,
                data.get("raw_data") or {},
                {**student_info, "network_urls": data.get("network_urls") or {}},
            )

    record = {
        "student_name": name,
        "student_email": str(data.get("student_email") or "").strip().lower(),
        "graduation_year": data.get("graduation_year"),
        "course": data.get("course"),
        "networks": data.get("networks", data.get("social_networks", [])),
        "network_urls": data.get("network_urls", {}),
        "raw_data": data.get("raw_data", {}),
        "extracted_content": content,
    }

    if data.get("id"):
        record["id"] = data["id"]
    if data.get("remote_id"):
        record["remote_id"] = data["remote_id"]
    return aluno_repository.upsert_by_name(record)


def delete_egresso(record_id: str) -> bool:
    return aluno_repository.delete(record_id)
