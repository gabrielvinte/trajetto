import io
from functools import wraps
from threading import BoundedSemaphore

from flask import send_file

from backend.auth import AccessError, current_user, store

_pdf_slots = BoundedSemaphore(2)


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
