import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from backend.analysis import enrich_career_analysis, preserve_linkedin_evidence
from backend.followup import QUESTIONS, UNKNOWN, ground_followup
from backend.google_research import ORGANIZATION_QUESTION, SOURCE
from backend.services.agent_service import (
    analyze_with_agent,
    ensure_agent_configured,
    suggest_organization_type,
)
from backend.services.discovery_service import collect_configured_sources
from backend.services.lattes_service import compact_lattes_data

logger = logging.getLogger(__name__)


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
    collected_at = datetime.now(UTC).isoformat()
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

    if on_progress:
        on_progress("analyzing", "Gerando o relatório.")
    agent_sources = dict(source_data)
    if isinstance(source_data.get("Lattes"), dict):
        agent_sources["Lattes"] = compact_lattes_data(source_data["Lattes"])
    ai_result = dict(
        analyze_with_agent(resolved_student, agent_sources, allow_local_http=allow_local_http)
    )
    research = ai_result.pop("pesquisa_google", None)
    source_summary = dict(collection.get("source_summary") or {})
    checked = len(research["consultadas"]) if research else 0
    notice = (
        "O agente não confirmou consultas no Google nesta análise."
        if not checked
        else f"O agente confirmou consultas no Google para {checked} de {len(QUESTIONS)} perguntas."
        if checked < len(QUESTIONS)
        else ""
    )
    if research:
        source_data = {**source_data, SOURCE: research}
    source_summary[SOURCE] = {
        "encontrado": any(research["resultados"]) if research else False,
        "status": "consultado" if checked else "indisponivel",
        "aviso": notice,
    }
    if notice:
        ai_result["limitacoes"] = [notice, *(ai_result.get("limitacoes") or [])]
    final_result = enrich_career_analysis(
        preserve_linkedin_evidence(ai_result, source_data), resolved_student
    )
    final_result = ground_followup(final_result, source_data, resolved_student)
    company = final_result.get("empresa_atual")
    organization = final_result["respostas_acompanhamento"][ORGANIZATION_QUESTION]
    if isinstance(company, str) and 0 < len(company) <= 250 and organization["resposta"] == UNKNOWN:
        try:
            suggested = suggest_organization_type(company, allow_local_http=allow_local_http)
        except (RuntimeError, ValueError) as exc:
            logger.warning(
                "Consulta complementar de organização indisponível (%s).", type(exc).__name__
            )
        else:
            if suggested:
                final_result["sugestao_organizacao"] = {"empresa": company, "tipo": suggested}
    final_result["consulta_fontes_em"] = collected_at

    return {
        "student_data": resolved_student,
        "raw_data": {"fontes": source_summary, **source_data},
        "source_discovery": source_summary,
        "extracted_content": final_result,
    }
