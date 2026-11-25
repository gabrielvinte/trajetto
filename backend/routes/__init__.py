import io
from functools import wraps
from threading import BoundedSemaphore

from flask import send_file

from backend.auth import AccessError, current_user, store
from backend.jobs.analysis_worker import get_status

_pdf_slots = BoundedSemaphore(2)


def resolve_analysis_payload(data):
    """Usa a coleta original ao salvar ou exportar uma análise recém-concluída."""
    if "analysis_id" not in data:
        return data
    user = current_user()
    if not user["is_owner"] and "analysis.run" not in user["permissions"]:
        raise AccessError("Esta ação não está disponível para o seu cargo.", 403, "FORBIDDEN")
    identifier = data["analysis_id"]
    status = get_status(identifier, str(user["id"])) if isinstance(identifier, str) else {}
    if status.get("status") != "completed":
        raise AccessError("Análise concluída não encontrada.", 404, "ANALYSIS_NOT_FOUND")
    student = status["student_data"]
    return {
        **{key: data[key] for key in ("id", "remote_id") if key in data},
        "student_name": student["name"],
        "student_email": student.get("email"),
        "course": student.get("course"),
        "graduation_year": student.get("graduation_year"),
        "network_urls": student.get("network_urls", {}),
        "networks": student.get("social_networks", []),
        "raw_data": status["raw_data"],
        "extracted_content": status["extracted_content"],
    }


def limited_pdf(handler):
    @wraps(handler)
    def guarded(*args, **kwargs):
        store().rate_limit("pdf:" + str(current_user()["id"]), limit=20, window=60)
        if not _pdf_slots.acquire(blocking=False):
            raise AccessError(
                "Há documentos em preparação. Tente novamente em instantes.", 429, "PDF_BUSY"
            )
        try:
            return handler(*args, **kwargs)
        finally:
            _pdf_slots.release()

    return guarded


def pdf_response(document: tuple[bytes, str]):
    content, filename = document
    return send_file(
        io.BytesIO(content),
        mimetype="application/pdf",
        as_attachment=True,
        download_name=filename,
    )
