"""Dados de pesquisa devolvidos pelo workflow autenticado do agente."""

import ipaddress
import re
from urllib.parse import urlsplit

from backend.utils.normalization import normalize_text

SOURCE = "Google"
ORGANIZATION_QUESTION = "tipo_organizacao"


def public_source_url(value):
    if not isinstance(value, str) or len(value) > 2048 or re.search(r"[\\\x00-\x20\x7f]", value):
        return ""
    try:
        url = urlsplit(value)
        host = url.hostname or ""
        if (
            url.scheme != "https"
            or "." not in host
            or host.endswith((".local", ".internal", ".localhost", ".test"))
            or url.username is not None
            or url.password is not None
            or url.port not in (443, None)
        ):
            return ""
        try:
            ipaddress.ip_address(host)
        except ValueError:
            return (
                value
                if re.fullmatch(r"[A-Za-z0-9.-]+", host) and host.rsplit(".", 1)[-1].isalpha()
                else ""
            )
    except ValueError:
        return ""
    return ""


def normalize_google_research(payload, questions):
    if not isinstance(payload, dict) or payload.get("provedor") != "google":
        return None
    consulted = payload.get("consultadas")
    if not isinstance(consulted, list):
        return None
    checked = [key for key in questions if key in consulted[:40]]
    if not checked:
        return None
    results = []
    entries = payload.get("resultados")
    if not isinstance(entries, list):
        return None
    for item in entries[:24]:
        # Posição preservada para os JSON Pointers devolvidos pelo agente.
        results.append(None)
        if not isinstance(item, dict):
            continue
        question, title, excerpt, url = (
            item.get(key) for key in ("pergunta", "titulo", "trecho", "url")
        )
        if (
            question in checked
            and isinstance(title, str)
            and 0 < len(title) <= 300
            and isinstance(excerpt, str)
            and 0 < len(excerpt) <= 2000
            and (source := public_source_url(url))
        ):
            title, excerpt = normalize_text(title), normalize_text(excerpt)
            if title and excerpt:
                results[-1] = {
                    "pergunta": question,
                    "titulo": title,
                    "trecho": excerpt,
                    "url": source,
                }
    return {"provedor": "google", "consultadas": checked, "resultados": results}
