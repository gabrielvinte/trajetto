from collections.abc import Callable
from typing import Any

from backend.analysis import enrich_career_analysis, preserve_linkedin_evidence
from backend.services.agent_service import analyze_with_agent, ensure_agent_configured
from backend.services.discovery_service import collect_configured_sources


def _source_details(collection: dict[str, Any]) -> str:
    summaries = collection.get("source_summary") or {}
    if not summaries:
        return "nenhuma fonte informada"

    details = []
    for name, item in summaries.items():
        status = item.get("status") or "não executado"
        error = str(item.get("erro") or "").strip()
        warning = str(item.get("aviso") or "").strip()

        text = f"{name}: {status}"
        if error:
            text += f" — {error}"
        elif warning:
            text += f" — {warning}"
        details.append(text)

    return "; ".join(details)


def run_analysis(
    student_info: dict[str, Any],
    on_progress: Callable[[str, str], None] | None = None,
    *,
    allow_local_http: bool = False,
) -> dict[str, Any]:
    ensure_agent_configured(allow_local_http=allow_local_http)
    collection = collect_configured_sources(student_info)
    source_data = collection.get("sources") or {}
    source_results = collection.get("source_results") or {}

    linkedin_ok = bool((source_results.get("LinkedIn") or {}).get("encontrado"))
    lattes_ok = bool((source_results.get("Lattes") or {}).get("encontrado"))

    if not linkedin_ok and not lattes_ok:
        raise ValueError(
            "Nenhuma das fontes principais informadas pôde ser coletada. "
            f"Detalhes: {_source_details(collection)}."
        )

    if not source_data:
        raise ValueError(
            "Nenhuma fonte pública retornou dados suficientes para a análise. "
            f"Resultado: {_source_details(collection)}."
        )

    resolved_student = dict(student_info)
    resolved_student["social_networks"] = collection.get("networks") or []
    resolved_student["network_urls"] = collection.get("network_urls") or {}

    raw_data = {
        "fontes": collection.get("source_summary") or {},
        **source_data,
    }

    if on_progress:
        on_progress("analyzing", "Gerando o relatório.")
    ai_result = analyze_with_agent(resolved_student, source_data, allow_local_http=allow_local_http)
    final_result = enrich_career_analysis(
        preserve_linkedin_evidence(ai_result, source_data), resolved_student
    )

    return {
        "student_data": resolved_student,
        "raw_data": raw_data,
        "source_discovery": collection.get("source_summary") or {},
        "extracted_content": final_result,
    }
