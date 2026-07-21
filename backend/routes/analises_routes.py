from flask import Blueprint, jsonify, request
from backend.jobs.analysis_worker import create_analysis, get_status, get_latest_status, clear_latest

analises_bp = Blueprint("analises", __name__)


@analises_bp.post("/execute")
def execute_compat():
    data = request.get_json(silent=True) or {}
    name = (data.get("student_name") or "").strip()
    if not name:
        return jsonify({"success": False, "error": "Nome do egresso é obrigatório"}), 400

    student_info = {
        "name": name,
        "email": data.get("student_email", ""),
        "graduation_year": data.get("graduation_year", ""),
        "course": data.get("course", ""),
        "social_networks": data.get("social_networks", []),
        "network_urls": data.get("network_urls", {}),
    }
    analysis_id = create_analysis(student_info)
    return jsonify({"success": True, "message": "Análise iniciada", "analysis_id": analysis_id, "student": name}), 202


@analises_bp.post("/analises")
def create_analysis_route():
    return execute_compat()


@analises_bp.get("/analises/<analysis_id>/status")
def analysis_status(analysis_id: str):
    status = get_status(analysis_id)
    if not status:
        return jsonify({"success": False, "message": "Análise não encontrada"}), 404
    status["success"] = True
    return jsonify(status)


@analises_bp.get("/status")
def status_compat():
    status = get_latest_status()
    status["success"] = True
    return jsonify(status)


@analises_bp.post("/clear")
def clear_status():
    clear_latest()
    return jsonify({"success": True, "message": "Status limpo"})
