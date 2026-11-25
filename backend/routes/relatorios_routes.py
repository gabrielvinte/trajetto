import logging

from flask import Blueprint, jsonify, request
from werkzeug.exceptions import RequestEntityTooLarge

from backend.auth import body
from backend.routes import limited_pdf, pdf_response, resolve_analysis_payload
from backend.services.pdf_service import build_egresso_pdf, build_institutional_pdf
from backend.services.report_service import build_report
from backend.validation import validate_saved_record

relatorios_bp = Blueprint("relatorios", __name__)
logger = logging.getLogger(__name__)


def _report():
    return build_report(
        course=str(request.args.get("course") or "").strip(),
        year=str(request.args.get("year") or "").strip(),
    )


@relatorios_bp.get("/relatorio")
def get_relatorio():
    try:
        return jsonify(_report()), 200
    except Exception:
        logger.exception("Falha ao consolidar o relatório.")
        return jsonify(
            {
                "success": False,
                "message": "Não foi possível preparar o relatório agora. Tente novamente em instantes.",
            }
        ), 503


@relatorios_bp.post("/relatorio/egresso/pdf")
@limited_pdf
def export_egresso_pdf():
    if len(request.get_data()) > 1024 * 1024:
        raise RequestEntityTooLarge()
    payload = resolve_analysis_payload(body())
    try:
        validate_saved_record(payload)
        return pdf_response(build_egresso_pdf(payload))
    except ValueError:
        return jsonify(success=False, message="Confira os dados da análise antes de exportar."), 400
    except Exception:
        logger.exception("Falha ao gerar documento individual.")
        return jsonify(
            {
                "success": False,
                "message": "Não foi possível preparar o documento. Tente novamente em instantes.",
            }
        ), 500


@relatorios_bp.get("/relatorio/pdf")
@limited_pdf
def export_relatorio_pdf():
    try:
        return pdf_response(build_institutional_pdf(_report()))
    except Exception:
        logger.exception("Falha ao exportar o relatório institucional.")
        return jsonify(
            {
                "success": False,
                "message": "Não foi possível exportar o relatório. Tente novamente em instantes.",
            }
        ), 503
