from __future__ import annotations

import re
from typing import Any

import requests

from backend.services.http_transport import read_response_json
from config import settings

ORCID_PATTERN = re.compile(r"\b\d{4}-\d{4}-\d{4}-[\dX]{4}\b", re.IGNORECASE)
ORCID_RECORD_URL = "https://pub.orcid.org/v3.0/{orcid}/record"


def _headers() -> dict[str, str]:
    headers = {
        "Accept": "application/vnd.orcid+json",
        "User-Agent": "Trajetto/1.0 (acompanhamento institucional de egressos)",
    }
    if settings.orcid_access_token:
        headers["Authorization"] = f"Bearer {settings.orcid_access_token}"
    return headers


def extract_orcid(value: str) -> str:
    match = ORCID_PATTERN.search(str(value or ""))
    return match.group(0).upper() if match else ""


def _compact(value: Any, depth: int = 0) -> Any:
    if depth >= 6:
        return str(value)[:1200]
    if isinstance(value, list):
        return [_compact(item, depth + 1) for item in value[:8]]
    if isinstance(value, dict):
        return {str(key): _compact(item, depth + 1) for key, item in value.items()}
    if isinstance(value, str):
        return value[:1800]
    return value


def get_orcid_data(url_or_id: str) -> dict[str, Any]:
    orcid = extract_orcid(url_or_id)
    if not orcid:
        return {"erro": "Link ou identificador ORCID inválido."}

    try:
        response = requests.get(
            ORCID_RECORD_URL.format(orcid=orcid),
            headers=_headers(),
            timeout=25,
            allow_redirects=False,
            stream=True,
        )
        if response.status_code != 200:
            response.close()
            return {
                "erro": f"ORCID retornou status {response.status_code}.",
                "orcid": orcid,
            }
        return {
            "orcid": orcid,
            "url": f"https://orcid.org/{orcid}",
            "registro_publico": _compact(read_response_json(response)),
        }
    except requests.RequestException:
        return {"erro": "Não foi possível consultar o ORCID.", "orcid": orcid}
    except ValueError:
        return {"erro": "O ORCID retornou uma resposta inválida.", "orcid": orcid}
