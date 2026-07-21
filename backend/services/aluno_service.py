from typing import Any, Dict, List, Optional
from backend.repositories.aluno_repository import aluno_repository
from backend.services.impact_service import calculate_impact


def list_egressos() -> List[Dict[str, Any]]:
    return aluno_repository.list_all()


def get_egresso(record_id: str) -> Optional[Dict[str, Any]]:
    return aluno_repository.get_by_id(record_id)


def save_egresso(data: Dict[str, Any]) -> Dict[str, Any]:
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
        content = calculate_impact(content, data.get("raw_data") or {}, student_info)

    record = {
        "student_name": name,
        "student_email": data.get("student_email"),
        "graduation_year": data.get("graduation_year"),
        "course": data.get("course"),
        "networks": data.get("networks", data.get("social_networks", [])),
        "network_urls": data.get("network_urls", {}),
        "raw_data": data.get("raw_data", {}),
        "extracted_content": content,
    }

    if data.get("id"):
        record["id"] = data.get("id")
    return aluno_repository.upsert_by_name(record)


def delete_egresso(record_id: str) -> bool:
    return aluno_repository.delete(record_id)
