from flask import Blueprint, current_app, jsonify, request

from backend.auth import AccessError, body, current_user, store
from backend.errors import AnalysisServiceError
from backend.jobs.analysis_worker import (
    clear_latest,
    create_analysis,
    get_latest_status,
    get_status,
)
from backend.security import is_loopback_origin
from backend.services.agent_service import ensure_agent_configured
from backend.validation import validate_analysis_input

analises_bp = Blueprint("analises", __name__)


def _network_urls(data: dict) -> dict[str, str]:
    urls: dict[str, str] = {}

    linkedin = str(data.get("linkedin_url") or "").strip()
    lattes = str(data.get("lattes_url") or "").strip()
    if linkedin:
        urls["LinkedIn"] = linkedin
    if lattes:
        urls["Lattes"] = lattes

    for source, url in (data.get("network_urls") or {}).items():
        source_name = str(source or "").strip()
        source_url = str(url or "").strip()
        if source_name and source_url:
            urls[source_name] = source_url

    for item in data.get("additional_networks") or []:
        if not isinstance(item, dict):
            continue
        source_name = str(item.get("name") or "").strip()
        source_url = str(item.get("url") or "").strip()
        if source_name and source_url:
            urls[source_name] = source_url

    return urls


@analises_bp.post("/execute")
@analises_bp.post("/analises")
def create_analysis_route():
    data = body()
    validate_analysis_input(data)
    name = str(data.get("student_name") or "").strip()
    if not name:
        return jsonify({"success": False, "error": "Nome do egresso é obrigatório"}), 400

    network_urls = _network_urls(data)
    if not network_urls.get("LinkedIn") and not network_urls.get("Lattes"):
        return jsonify(
            {
                "success": False,
                "error": "Informe pelo menos o link do LinkedIn ou do Currículo Lattes.",
            }
        ), 400

    student_info = {
        "name": name,
        "email": str(data.get("student_email") or "").strip(),
        "graduation_year": str(data.get("graduation_year") or "").strip(),
        "course": str(data.get("course") or "").strip(),
        "network_urls": network_urls,
        "social_networks": list(network_urls.keys()),
    }
    allow_local_http = (
        current_app.config["APP_ENV"] == "development"
        and is_loopback_origin(current_app.config["PUBLIC_ORIGIN"])
        and request.remote_addr in {"127.0.0.1", "::1"}
    )
    try:
        ensure_agent_configured(allow_local_http=allow_local_http)
    except AnalysisServiceError as exc:
        current_app.logger.warning("Análise indisponível: %s", exc)
        raise AccessError(exc.public_message, 503, "ANALYSIS_UNAVAILABLE") from None

    user_id = str(current_user()["id"])
    store().rate_limit("analysis:" + user_id, limit=30, window=3600)
    analysis_id = create_analysis(student_info, user_id, allow_local_http=allow_local_http)
    return jsonify(
        {
            "success": True,
            "message": "Análise iniciada",
            "analysis_id": analysis_id,
            "student": name,
        }
    ), 202


@analises_bp.get("/analises/<analysis_id>/status")
def analysis_status(analysis_id: str):
    status = get_status(analysis_id, str(current_user()["id"]))
    if not status:
        return jsonify({"success": False, "message": "Análise não encontrada"}), 404
    status["success"] = True
    return jsonify(status)


@analises_bp.get("/status")
def latest_analysis_status():
    status = get_latest_status(str(current_user()["id"]))
    status["success"] = True
    return jsonify(status)


@analises_bp.post("/clear")
def clear_status():
    clear_latest(str(current_user()["id"]))
    return jsonify({"success": True, "message": "Status limpo"})
