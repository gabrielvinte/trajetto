import copy
import logging
import threading
import time
import uuid
from datetime import UTC, datetime
from typing import Any

from backend.auth import AccessError
from backend.errors import AnalysisValidationError, analysis_error
from backend.services.analysis_service import run_analysis

logger = logging.getLogger(__name__)

_lock = threading.Lock()
_statuses: dict[str, dict[str, Any]] = {}
_latest_by_user: dict[str, str] = {}
_owners: dict[str, str] = {}
_deadlines: dict[str, float] = {}


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _set(analysis_id: str, **updates: Any) -> None:
    with _lock:
        status = _statuses.get(analysis_id)
        if status is None:
            return
        status.update(updates)
        status["updated_at"] = _now()
        if not status.get("running"):
            _deadlines[analysis_id] = time.monotonic() + 3600


def create_analysis(
    student_info: dict[str, Any], user_id: str, *, allow_local_http: bool = False
) -> str:
    # O worker conserva uma cópia própria: alterações posteriores do chamador
    # não podem trocar os perfis consultados nem modificar o status publicado.
    student_info = copy.deepcopy(student_info)
    analysis_id = str(uuid.uuid4())
    with _lock:
        _prune()
        running = [key for key, value in _statuses.items() if value.get("running")]
        if len(running) >= 4 or any(_owners.get(key) == user_id for key in running):
            raise AccessError("Aguarde a análise em andamento antes de iniciar outra.", 429)
        _latest_by_user[user_id] = analysis_id
        _owners[analysis_id] = user_id
        _statuses[analysis_id] = {
            "analysis_id": analysis_id,
            "running": True,
            "status": "queued",
            "progress": "Preparando a coleta.",
            "error": None,
            "student_data": student_info,
            "raw_data": None,
            "source_discovery": {},
            "extracted_content": None,
            "created_at": _now(),
            "updated_at": _now(),
        }

    try:
        threading.Thread(
            target=_run_background, args=(analysis_id, student_info, allow_local_http), daemon=True
        ).start()
    except RuntimeError:
        _set(
            analysis_id, running=False, status="failed", error="Não foi possível iniciar a análise."
        )
        raise
    return analysis_id


def _run_background(
    analysis_id: str, student_info: dict[str, Any], allow_local_http: bool = False
) -> None:
    try:
        _set(
            analysis_id,
            running=True,
            status="collecting",
            error=None,
            progress="Consultando os perfis informados.",
        )
        result = run_analysis(
            student_info,
            on_progress=lambda status, progress: _set(
                analysis_id, status=status, progress=progress
            ),
            allow_local_http=allow_local_http,
        )
        _set(
            analysis_id,
            status="completed",
            running=False,
            progress="Análise concluída.",
            source_payload_available=True,
            **result,
        )
    except Exception as exc:
        if isinstance(exc, AnalysisValidationError):
            logger.error(
                "Falha na análise %s: campo=%s; regra=%s; campos ausentes=%s",
                analysis_id,
                exc.field,
                exc.rule,
                ", ".join(exc.missing_fields) or "nenhum",
            )
        else:
            logger.exception("Falha na análise %s", analysis_id)
        _set(
            analysis_id,
            status="failed",
            running=False,
            progress="",
            error=analysis_error(exc),
        )


def _prune() -> None:
    expired = [key for key, deadline in _deadlines.items() if deadline <= time.monotonic()]
    completed = [key for key, value in _statuses.items() if not value.get("running")]
    for key in set(expired + completed[: max(0, len(_statuses) - 128)]):
        _statuses.pop(key, None)
        _owners.pop(key, None)
        _deadlines.pop(key, None)
    for user_id, key in list(_latest_by_user.items()):
        if key not in _statuses:
            del _latest_by_user[user_id]


def get_status(analysis_id: str, user_id: str) -> dict[str, Any]:
    with _lock:
        _prune()
        if _owners.get(analysis_id) != user_id:
            return {}
        return copy.deepcopy(_statuses.get(analysis_id) or {})


def get_latest_status(user_id: str) -> dict[str, Any]:
    with _lock:
        _prune()
        latest = _latest_by_user.get(user_id)
        if latest and latest in _statuses:
            return copy.deepcopy(_statuses[latest])
        return {
            "running": False,
            "status": "idle",
            "progress": "Aguardando nova análise.",
            "error": None,
            "student_data": {},
            "raw_data": None,
            "source_discovery": {},
            "extracted_content": None,
        }


def clear_latest(user_id: str) -> None:
    with _lock:
        _latest_by_user.pop(user_id, None)
