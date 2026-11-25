import logging

from flask import Blueprint, jsonify, request

from backend.auth import body
from backend.routes import limited_pdf, pdf_response, resolve_analysis_payload
from backend.services.aluno_service import (
    delete_egresso,
    get_egresso,
    list_egressos_page,
    save_egresso,
)
from backend.services.pdf_service import build_egresso_pdf

alunos_bp = Blueprint("alunos", __name__)
logger = logging.getLogger(__name__)


@alunos_bp.get("/students")
def get_students():
    try:
        page = int(request.args.get("page", 1))
        page_size = int(request.args.get("page_size", 25))
        result = list_egressos_page(
            page=page,
            page_size=page_size,
            **{
                key: str(request.args.get(key) or "").strip()
                for key in ("q", "course", "year", "employment", "relation")
            },
        )
        return jsonify(result), 200
    except (ValueError, TypeError):
        return jsonify(
            {
                "success": False,
                "message": "Não foi possível aplicar esses filtros. Confira a página e a quantidade de registros.",
            }
        ), 400
    except Exception:
        logger.exception("Falha ao consultar a base de egressos.")
        return jsonify(
            {
                "success": False,
                "message": "Não foi possível carregar a base agora. Tente novamente em instantes.",
            }
        ), 503


@alunos_bp.get("/students/<record_id>")
def get_student(record_id: str):
    student = get_egresso(record_id)
    if not student:
        return jsonify({"success": False, "message": "Egresso não encontrado"}), 404
    return jsonify({"success": True, "student": student, "egresso": student}), 200


@alunos_bp.get("/students/<record_id>/pdf")
@limited_pdf
def get_student_pdf(record_id: str):
    student = get_egresso(record_id)
    if not student:
        return jsonify({"success": False, "message": "Egresso não encontrado"}), 404
    try:
        return pdf_response(build_egresso_pdf(student))
    except Exception:
        logger.exception("Falha ao gerar PDF do egresso.")
        return jsonify(
            {
                "success": False,
                "message": "Não foi possível preparar o documento. Tente novamente em instantes.",
            }
        ), 500


@alunos_bp.delete("/students/<record_id>")
def delete_student(record_id: str):
    try:
        if not delete_egresso(record_id):
            return jsonify(
                {
                    "success": False,
                    "message": "Esse registro já foi removido ou não está disponível.",
                }
            ), 404
        return jsonify({"success": True}), 200
    except Exception:
        logger.exception("Falha ao excluir o egresso.")
        return jsonify(
            {
                "success": False,
                "message": "Não foi possível excluir o registro agora. Tente novamente em instantes.",
            }
        ), 503


@alunos_bp.post("/save")
def save_student():
    data = resolve_analysis_payload(body())
    try:
        record = save_egresso(data)
        storage_status = record.get("storage_status", "local")
        if storage_status == "supabase":
            message = "Resultado salvo na base compartilhada."
        elif storage_status == "local-fallback":
            message = "Resultado salvo neste computador. A sincronização com a base compartilhada está pendente."
        else:
            message = "Resultado salvo localmente."
        return jsonify(
            {
                "success": True,
                "message": message,
                "storage_status": storage_status,
                "sync_error": "A sincronização com a base compartilhada está pendente."
                if record.get("sync_error")
                else None,
                "student": record,
            }
        ), 200
    except ValueError as exc:
        return jsonify({"success": False, "message": str(exc)}), 400
    except Exception:
        logger.exception("Falha ao salvar o egresso.")
        return jsonify(
            {
                "success": False,
                "message": "Não foi possível salvar o registro agora. Tente novamente em instantes.",
            }
        ), 500
