from flask import Blueprint, jsonify
from backend.services.report_service import build_report

relatorios_bp = Blueprint("relatorios", __name__)


@relatorios_bp.get("/relatorio")
def get_relatorio():
    try:
        return jsonify(build_report()), 200
    except Exception as exc:
        return jsonify({"success": False, "message": str(exc)}), 500
