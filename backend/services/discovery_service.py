from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import partial
from typing import Any

from backend.services.github_service import get_github_data
from backend.services.lattes_service import get_lattes_data
from backend.services.linkedin_service import get_linkedin_data
from backend.services.orcid_service import get_orcid_data

CEST_NAME = "Centro Universitário Santa Terezinha (CEST)"


def _source_summary(result: dict[str, Any]) -> dict[str, Any]:
    return {
        "encontrado": bool(result.get("encontrado")),
        "status": result.get("status"),
        "url": result.get("url"),
        "erro": result.get("erro"),
        "aviso": result.get("aviso"),
        "http_status": result.get("http_status"),
        "integration_status": result.get("integration_status"),
    }


def _safe_call(name: str, callback: Callable[[], dict[str, Any]]) -> tuple[str, dict[str, Any]]:
    try:
        result = callback()
        if isinstance(result, dict):
            return name, result
        return name, {
            "encontrado": False,
            "status": "erro_interno",
            "erro": "O conector retornou uma estrutura inválida.",
        }
    except Exception:
        return name, {
            "encontrado": False,
            "status": "erro_interno",
            "erro": f"Não foi possível consultar a fonte {name}.",
        }


def _profile_result(
    name: str, url: str, collect: Callable[[str], dict[str, Any]]
) -> dict[str, Any]:
    data = collect(url)
    if data.get("erro"):
        status_map = {
            "sem_creditos": "sem_creditos",
            "missing_key": "chave_ausente",
            "invalid_input": "link_invalido",
            "provider_error": "indisponibilidade_provedor",
            "connection_error": "erro_conexao",
        }
        integration_status = str(data.get("integration_status") or "erro_integracao")
        return {
            "encontrado": False,
            "status": status_map.get(integration_status, "erro_integracao")
            if name == "LinkedIn"
            else "erro_coleta",
            "url": url,
            "erro": data["erro"],
            "http_status": data.get("http_status"),
            "integration_status": data.get("integration_status"),
        }
    result = {"encontrado": True, "status": "extraido", "fonte": name, "url": url, "dados": data}
    metadata = data.get("_trajetto_integracao")
    if name == "LinkedIn" and isinstance(metadata, dict):
        certificates = metadata.get("certificacoes")
        if metadata.get("modo") == "fallback_parcial":
            result.update(
                status="parcial",
                aviso="A LinkdAPI retornou apenas parte do perfil do LinkedIn.",
            )
        elif isinstance(certificates, dict) and certificates.get("status") == "indisponivel":
            result["aviso"] = "A seção de certificações do LinkedIn ficou indisponível."
    return result


def _registered_only_result(name: str, url: str) -> dict[str, Any]:
    return {
        "encontrado": False,
        "status": "registrada_sem_conector",
        "url": url,
        "aviso": f"A fonte {name} foi registrada, mas ainda não possui coletor automático nesta versão.",
    }


def collect_configured_sources(student_info: dict[str, Any]) -> dict[str, Any]:
    """Coleta somente as fontes explicitamente informadas no formulário."""
    name = str(student_info.get("name") or "").strip()
    course = str(student_info.get("course") or "").strip()
    network_urls = {
        str(source).strip(): str(url).strip()
        for source, url in (student_info.get("network_urls") or {}).items()
        if str(source).strip() and str(url).strip()
    }

    tasks: dict[str, Callable[[], dict[str, Any]]] = {}

    if network_urls.get("LinkedIn"):
        tasks["LinkedIn"] = partial(
            _profile_result, "LinkedIn", network_urls["LinkedIn"], get_linkedin_data
        )

    if network_urls.get("Lattes"):
        tasks["Lattes"] = partial(
            get_lattes_data,
            student_name=name,
            lattes_url_or_id=network_urls["Lattes"],
            institution=CEST_NAME,
            course=course,
        )

    for source_name, url in network_urls.items():
        if source_name in {"LinkedIn", "Lattes"}:
            continue
        normalized = source_name.casefold()
        if normalized == "github":
            tasks[source_name] = partial(_profile_result, source_name, url, get_github_data)
        elif normalized == "orcid":
            tasks[source_name] = partial(_profile_result, source_name, url, get_orcid_data)
        else:
            tasks[source_name] = partial(_registered_only_result, source_name, url)

    source_results: dict[str, dict[str, Any]] = {}
    if tasks:
        with ThreadPoolExecutor(
            max_workers=min(4, len(tasks)), thread_name_prefix="trajetto-source"
        ) as executor:
            future_map = {
                executor.submit(_safe_call, source_name, callback): source_name
                for source_name, callback in tasks.items()
            }
            for future in as_completed(future_map):
                source_name, result = future.result()
                source_results[source_name] = result

    analysis_sources: dict[str, Any] = {}
    effective_urls: dict[str, str] = {}
    effective_networks: list[str] = []

    for source_name in tasks:
        result = source_results[source_name]
        if result.get("url"):
            effective_urls[source_name] = str(result["url"])
        elif network_urls.get(source_name):
            effective_urls[source_name] = network_urls[source_name]

        if not result.get("encontrado"):
            continue

        data = result.get("dados")
        if data not in (None, "", [], {}):
            analysis_sources[source_name] = data
            effective_networks.append(source_name)

    return {
        "sources": analysis_sources,
        "source_results": source_results,
        "source_summary": {
            source_name: _source_summary(result) for source_name, result in source_results.items()
        },
        "networks": effective_networks,
        "network_urls": {**network_urls, **effective_urls},
    }
