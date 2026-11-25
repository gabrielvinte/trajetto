from __future__ import annotations

import time
from typing import Any

import requests

from backend.services.http_transport import read_response_json
from backend.utils.normalization import extract_username
from config import settings

BASE_URL = "https://linkdapi.com/api/v1"
ACCOUNT_BASE_URL = "https://linkdapi.com/api/i/v1"
REQUEST_TIMEOUT = 30


def _headers() -> dict[str, str]:
    return {
        "X-linkdapi-apikey": settings.linkdapi_key,
        "Accept": "application/json",
    }


def _response_detail(payload: Any) -> str:
    """Usa mensagens do provedor somente para classificação interna de falhas."""
    if not isinstance(payload, dict):
        return ""
    detail = (
        payload.get("message")
        or payload.get("detail")
        or payload.get("error")
        or payload.get("errors")
    )
    return str(detail or "")[:1200]


def _credit_balance() -> dict[str, Any]:
    """Consulta o saldo sem devolver detalhes da conta ou credenciais."""
    try:
        response = requests.get(
            f"{ACCOUNT_BASE_URL}/credits/balance/k/",
            headers={
                "X-AUTHAPI-Key": settings.linkdapi_key,
                "Accept": "application/json",
            },
            timeout=REQUEST_TIMEOUT,
            allow_redirects=False,
            stream=True,
        )
        if response.status_code != 200:
            response.close()
            return {
                "ok": False,
                "http_status": response.status_code,
                "erro": "Não foi possível consultar o saldo da integração.",
            }
        payload = read_response_json(response)
    except (requests.RequestException, ValueError):
        return {"ok": False, "erro": "Não foi possível consultar o saldo da integração."}

    data = payload.get("data") if isinstance(payload, dict) else None
    balance = data.get("balance") if isinstance(data, dict) else None
    if not isinstance(balance, (int, float)) or isinstance(balance, bool):
        return {"ok": False, "erro": "O saldo da integração não pôde ser confirmado."}
    return {"ok": True, "balance": balance}


def _looks_like_credit_error(detail: str) -> bool:
    text = str(detail or "").casefold()
    return any(
        marker in text
        for marker in (
            "not enough credits",
            "insufficient credits",
            "enough credit",
        )
    )


def _unwrap_success_payload(payload: Any, *, allow_empty_list: bool = False) -> tuple[Any, str]:
    """
    Normaliza o envelope padrão da LinkdAPI.

    A API normalmente responde com {success, statusCode, message, data}.
    Também aceitamos respostas antigas que retornem diretamente o objeto.
    """
    if not isinstance(payload, dict):
        return None, "A LinkdAPI retornou uma estrutura inesperada."

    if payload.get("success") is False:
        detail = (
            payload.get("message")
            or payload.get("detail")
            or payload.get("error")
            or payload.get("errors")
            or "A LinkdAPI informou falha na operação."
        )
        return None, str(detail)

    if "data" in payload:
        data = payload.get("data")
        if data in (None, "", {}) or (data == [] and not allow_empty_list):
            return None, str(payload.get("message") or "A LinkdAPI não retornou dados do perfil.")
        return data, ""

    return payload, ""


def _request(
    endpoint: str, params: dict[str, str], *, retry_transient: bool = True
) -> dict[str, Any]:
    """Repete falhas transitórias uma vez, sem expor respostas internas do provedor."""
    attempts = 2 if retry_transient else 1
    last_result: dict[str, Any] | None = None

    for attempt in range(attempts):
        try:
            response = requests.get(
                f"{BASE_URL}{endpoint}",
                params=params,
                headers=_headers(),
                timeout=REQUEST_TIMEOUT,
                allow_redirects=False,
                stream=True,
            )
            status = response.status_code
            if 300 <= status < 400:
                response.close()
                return {
                    "ok": False,
                    "erro": "A integração do LinkedIn retornou um redirecionamento não permitido.",
                    "http_status": status,
                    "integration_status": "http_error",
                }
            try:
                payload = read_response_json(response)
            except ValueError:
                payload = None
        except requests.RequestException:
            last_result = {
                "ok": False,
                "erro": "Não foi possível conectar à integração do LinkedIn.",
                "integration_status": "connection_error",
            }
            if attempt + 1 < attempts:
                time.sleep(0.8)
                continue
            return last_result

        if status != 200:
            result = {
                "ok": False,
                "erro": f"A integração do LinkedIn retornou HTTP {status}.",
                "http_status": status,
                "integration_status": "http_error",
            }
            if _looks_like_credit_error(_response_detail(payload)):
                balance_info = _credit_balance()
                result["integration_status"] = "sem_creditos"
                result["credit_balance"] = balance_info.get("balance")
                result["erro"] = "O saldo da integração do LinkedIn é insuficiente para a consulta."
            elif status >= 500 and attempt + 1 < attempts:
                time.sleep(0.8)
                last_result = result
                continue
            return result

        if payload is None:
            result = {
                "ok": False,
                "erro": "A integração do LinkedIn retornou uma resposta inválida.",
                "http_status": status,
                "integration_status": "invalid_response",
            }
            if attempt + 1 < attempts:
                time.sleep(0.8)
                last_result = result
                continue
            return result

        data, envelope_error = _unwrap_success_payload(
            payload, allow_empty_list=endpoint == "/profile/certifications"
        )
        if envelope_error:
            lowered = envelope_error.casefold()
            transient = any(
                marker in lowered
                for marker in (
                    "try again later",
                    "an error occurred",
                    "temporarily unavailable",
                    "internal error",
                )
            )
            result = {
                "ok": False,
                "erro": "A integração do LinkedIn não conseguiu concluir a consulta.",
                "http_status": status,
                "integration_status": "provider_error" if transient else "api_error",
            }
            if _looks_like_credit_error(lowered):
                result["integration_status"] = "sem_creditos"
                result["erro"] = "O saldo da integração do LinkedIn é insuficiente para a consulta."
            elif transient and attempt + 1 < attempts:
                time.sleep(0.8)
                last_result = result
                continue
            return result

        return {
            "ok": True,
            "data": data,
            "http_status": status,
            "integration_status": "ok",
        }

    return last_result or {
        "ok": False,
        "erro": "Não foi possível consultar a integração do LinkedIn.",
        "integration_status": "unknown_error",
    }


def _extract_urn(data: Any) -> str:
    """Extrai uma URN de respostas diretas ou envelopadas da LinkdAPI."""
    if isinstance(data, str):
        value = data.strip()
        return value if value else ""

    if isinstance(data, list):
        for item in data:
            urn = _extract_urn(item)
            if urn:
                return urn
        return ""

    if not isinstance(data, dict):
        return ""

    candidates = [
        data.get("urn"),
        data.get("entityUrn"),
        data.get("entity_urn"),
        data.get("profileUrn"),
        data.get("profile_urn"),
        data.get("id"),
    ]
    for value in candidates:
        value = str(value or "").strip()
        if value:
            return value

    for key in ("profile", "result", "data"):
        if key in data:
            urn = _extract_urn(data.get(key))
            if urn:
                return urn
    return ""


def _complete_certifications(data: dict[str, Any], urn: str) -> dict[str, Any]:
    metadata = data.get("_trajetto_integracao")
    if not isinstance(metadata, dict):
        metadata = {}
        data["_trajetto_integracao"] = metadata

    existing = data.get("certifications")
    details = data.get("details")
    if not existing and isinstance(details, dict):
        existing = details.get("certifications")
    if isinstance(existing, list) and existing:
        data["certifications"] = existing
        metadata["certificacoes"] = {"status": "coletadas", "quantidade": len(existing)}
        return data

    # O perfil completo pode vir sem essa seção; o endpoint dedicado também é usado na coleta parcial.
    result = _request("/profile/certifications", {"urn": urn}, retry_transient=False) if urn else {}
    section = result.get("data")
    records = section.get("certifications") if isinstance(section, dict) else section
    if result.get("ok") and isinstance(records, list):
        data["certifications"] = records
        metadata["certificacoes"] = {
            "status": "coletadas" if records else "nenhuma_retornada",
            "quantidade": len(records),
        }
    else:
        metadata["certificacoes"] = {"status": "indisponivel", "quantidade": None}
        warning = "Não foi possível consultar a seção de certificações do LinkedIn nesta análise."
        warnings = metadata.setdefault("avisos", [])
        if isinstance(warnings, list) and warning not in warnings:
            warnings.append(warning)
    return data


def _fallback_profile(username: str, primary_error: str, urn: str = "") -> dict[str, Any]:
    """Coleta dados parciais por endpoints especializados.

    Quando já possuímos a URN, o fallback não depende de ``overview``. Isso é
    especialmente útil quando os endpoints que resolvem username apresentam
    instabilidade, mas os endpoints baseados em URN continuam disponíveis.
    """
    collected: dict[str, Any] = {}
    warnings = [
        f"A coleta completa do LinkedIn falhou e foi substituída por coleta parcial. Motivo: {primary_error}"
    ]

    resolved_urn = str(urn or "").strip()

    if not resolved_urn:
        overview = _request("/profile/overview", {"username": username})
        if overview.get("ok"):
            overview_data = overview.get("data")
            collected["overview"] = overview_data
            resolved_urn = _extract_urn(overview_data)
        else:
            warnings.append(str(overview.get("erro") or "Falha ao coletar overview do perfil."))

    if not resolved_urn and username:
        urn_lookup = _request("/profile/username-to-urn", {"username": username})
        if urn_lookup.get("ok"):
            resolved_urn = _extract_urn(urn_lookup.get("data"))
        else:
            warnings.append(str(urn_lookup.get("erro") or "Falha ao resolver URN do perfil."))

    if not resolved_urn:
        return {
            "erro": (
                f"Falha na coleta completa: {primary_error}. "
                "Também não foi possível resolver uma URN válida para executar a coleta parcial. "
                + " | ".join(warnings[1:])
            ),
            "username": username,
            "integration_status": "provider_error",
        }

    collected["urn"] = resolved_urn
    successful_specialized = 0

    details = _request("/profile/details", {"urn": resolved_urn})
    if details.get("ok"):
        collected["details"] = details.get("data")
        successful_specialized += 1
    else:
        warnings.append(str(details.get("erro") or "Falha ao coletar detalhes do perfil."))

    experience = _request("/profile/full-experience", {"urn": resolved_urn})
    if experience.get("ok"):
        collected["experience"] = experience.get("data")
        successful_specialized += 1
    else:
        warnings.append(str(experience.get("erro") or "Falha ao coletar experiência profissional."))

    education = _request("/profile/education", {"urn": resolved_urn})
    if education.get("ok"):
        collected["education"] = education.get("data")
        successful_specialized += 1
    else:
        warnings.append(str(education.get("erro") or "Falha ao coletar formação acadêmica."))

    collected["_trajetto_integracao"] = {
        "modo": "fallback_parcial",
        "username": username,
        "urn": resolved_urn,
        "avisos": warnings,
    }
    _complete_certifications(collected, resolved_urn)

    if (
        not successful_specialized
        and "overview" not in collected
        and not collected.get("certifications")
    ):
        return {
            "erro": (
                f"Falha na coleta completa: {primary_error}. "
                "A URN foi resolvida, mas os endpoints especializados da LinkdAPI também falharam. "
                + " | ".join(warnings[1:])
            ),
            "username": username,
            "urn": resolved_urn,
            "integration_status": "provider_error",
        }

    return collected


def get_linkedin_data(url_or_username: str) -> dict[str, Any]:
    """Coleta o perfil do LinkedIn explicitamente informado no formulário.

    Estratégia:
    1. Extrair username do link informado.
    2. Resolver a URN, identificador recomendado pela própria LinkdAPI.
    3. Consultar ``/profile/full`` preferencialmente pela URN.
    4. Se o endpoint completo falhar, usar endpoints especializados pela URN.
    5. Consultar as certificações separadamente quando não vierem no perfil.
    """
    raw_identifier = str(url_or_username or "").strip()
    if not raw_identifier:
        return {"erro": "Informe o link do LinkedIn.", "integration_status": "invalid_input"}

    urn = raw_identifier if raw_identifier.startswith("urn:li:") else ""
    username = "" if urn else extract_username(raw_identifier, "linkedin")
    if not username and not urn:
        return {
            "erro": "Link ou identificador do LinkedIn inválido.",
            "integration_status": "invalid_input",
        }

    if not settings.linkdapi_key:
        return {
            "erro": "LINKDAPI_KEY não configurada no arquivo .env.",
            "integration_status": "missing_key",
        }

    urn_resolution_error = ""
    if username and not urn:
        urn_lookup = _request("/profile/username-to-urn", {"username": username})
        if urn_lookup.get("ok"):
            urn = _extract_urn(urn_lookup.get("data"))
        else:
            urn_resolution_error = str(urn_lookup.get("erro") or "Falha ao resolver URN.")

    params = {"urn": urn} if urn else {"username": username}
    full = _request("/profile/full", params)

    if full.get("ok"):
        data = full.get("data")
        if isinstance(data, dict):
            data.setdefault(
                "_trajetto_integracao",
                {
                    "modo": "perfil_completo",
                    "username": username or None,
                    "urn": urn or _extract_urn(data) or None,
                    "avisos": (
                        [f"Não foi possível resolver a URN antes da coleta: {urn_resolution_error}"]
                        if urn_resolution_error
                        else []
                    ),
                },
            )
            return _complete_certifications(data, urn or _extract_urn(data))
        return {
            "erro": "A LinkdAPI retornou uma estrutura de perfil inesperada.",
            "username": username,
            "urn": urn,
            "integration_status": "invalid_response",
        }

    primary_error = str(full.get("erro") or "Falha desconhecida na coleta completa.")
    if urn_resolution_error:
        primary_error = f"{primary_error} | Resolução de URN: {urn_resolution_error}"

    if username or urn:
        return _fallback_profile(username, primary_error, urn=urn)

    return {
        "erro": primary_error,
        "http_status": full.get("http_status"),
        "username": username,
        "urn": urn,
        "integration_status": full.get("integration_status") or "failed",
    }
