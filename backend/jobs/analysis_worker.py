import threading
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from backend.services.analysis_service import run_analysis

_lock = threading.Lock()
_statuses: Dict[str, Dict[str, Any]] = {}
_latest_analysis_id: Optional[str] = None


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _set(analysis_id: str, **updates: Any) -> None:
    with _lock:
        status = _statuses.setdefault(analysis_id, {})
        status.update(updates)
        status["updated_at"] = _now()


def create_analysis(student_info: Dict[str, Any]) -> str:
    global _latest_analysis_id
    analysis_id = str(uuid.uuid4())
    with _lock:
        _latest_analysis_id = analysis_id
        _statuses[analysis_id] = {
            "analysis_id": analysis_id,
            "running": True,
            "status": "queued",
            "progress": "Análise registrada. Preparando coleta de dados públicos.",
            "error": None,
            "student_data": student_info,
            "raw_data": None,
            "extracted_content": None,
            "created_at": _now(),
            "updated_at": _now(),
        }

    thread = threading.Thread(target=_run_background, args=(analysis_id, student_info), daemon=True)
    thread.start()
    return analysis_id


def _run_background(analysis_id: str, student_info: Dict[str, Any]) -> None:
    try:
        _set(analysis_id, status="collecting", progress="Coletando dados públicos nas fontes informadas.")
        result = run_analysis(student_info)
        _set(analysis_id, status="completed", running=False, progress="Análise concluída.", **result)
    except Exception as exc:
        _set(analysis_id, status="failed", running=False, progress="Erro durante a análise.", error=str(exc))


def get_status(analysis_id: str) -> Dict[str, Any]:
    with _lock:
        return dict(_statuses.get(analysis_id) or {})


def get_latest_status() -> Dict[str, Any]:
    with _lock:
        if _latest_analysis_id and _latest_analysis_id in _statuses:
            return dict(_statuses[_latest_analysis_id])
        return {
            "running": False,
            "status": "idle",
            "progress": "Aguardando nova análise.",
            "error": None,
            "student_data": {},
            "raw_data": None,
            "extracted_content": None,
        }


def clear_latest() -> None:
    global _latest_analysis_id
    with _lock:
        _latest_analysis_id = None
