import json
import socket
from ipaddress import IPv4Address, IPv4Network
from typing import Any
from urllib.parse import SplitResult

import requests

from backend.analysis import build_analysis_prompt, validate_analysis
from backend.errors import ANALYSIS_UNAVAILABLE, AnalysisServiceError
from backend.security import is_loopback_origin, validate_agent_endpoint
from backend.services.http_transport import read_response_body
from config import settings

_LOCAL_AGENT_NETWORKS = tuple(
    map(IPv4Network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8"))
)


def ensure_agent_configured(*, allow_local_http: bool = False) -> SplitResult:
    missing = settings.missing_agent_settings
    if missing:
        raise AnalysisServiceError(
            "Configuração incompleta. Campos ausentes: " + ", ".join(missing) + ".",
            ANALYSIS_UNAVAILABLE,
        )
    try:
        allow_http = (
            allow_local_http
            and settings.iflow_allow_local_http
            and settings.environment == "development"
            and is_loopback_origin(settings.public_origin)
        )
        return validate_agent_endpoint(settings.iflow_webhook_url, allow_http=allow_http)
    except RuntimeError as exc:
        raise AnalysisServiceError(
            str(exc),
            ANALYSIS_UNAVAILABLE,
        ) from None


def _post_local_agent(
    endpoint: SplitResult, headers: dict[str, str], options: dict[str, Any]
) -> requests.Response:
    port = endpoint.port or 80
    try:
        addresses = socket.getaddrinfo(endpoint.hostname, port, socket.AF_INET, socket.SOCK_STREAM)
    except OSError:
        raise AnalysisServiceError(
            "Não foi possível resolver o endereço interno do agente.", ANALYSIS_UNAVAILABLE
        ) from None
    candidates = [IPv4Address(item[4][0]) for item in addresses]
    if not candidates or any(
        not any(address in network for network in _LOCAL_AGENT_NETWORKS) for address in candidates
    ):
        raise AnalysisServiceError(
            "O agente HTTP de desenvolvimento precisa apontar para um IPv4 privado ou de loopback.",
            ANALYSIS_UNAVAILABLE,
        )
    # Usa o IP já validado para impedir uma nova resolução DNS ou o envio por um proxy de ambiente.
    target = endpoint._replace(netloc=f"{candidates[0]}:{port}").geturl()
    with requests.Session() as client:
        client.trust_env = False
        return client.post(target, headers={**headers, "Host": endpoint.netloc}, **options)


def build_agent_payload(
    student_info: dict[str, Any], source_data: dict[str, Any]
) -> dict[str, str]:
    return {
        "nome_aplicacao": settings.iflow_application_name,
        "prompt": build_analysis_prompt(student_info, source_data),
        "provider": settings.iflow_provider,
    }


def _parse_agent_response(response: requests.Response) -> dict[str, Any]:
    body = read_response_body(response)
    if not body or not body.strip():
        raise ValueError(
            "O webhook retornou uma resposta vazia "
            f"(HTTP {response.status_code}, {len(body)} bytes)."
        )
    try:
        payload = json.loads(body)
    except (UnicodeError, ValueError, RecursionError):
        raise ValueError("O webhook retornou uma resposta que não é JSON válido.") from None

    if not isinstance(payload, dict):
        raise ValueError("O webhook retornou uma estrutura inesperada; esperado o campo resposta.")
    if payload.get("error") or payload.get("erro"):
        raise ValueError(
            "O webhook informou um erro ao executar o agente. Confira a execução no iFlow."
        )
    result = payload.get("resposta")
    if isinstance(result, str):
        text = result.strip()
        # Alguns modelos ainda envolvem o JSON em um bloco Markdown.
        lines = text.splitlines()
        if (
            len(lines) >= 3
            and lines[0].strip().lower() in {"```", "```json"}
            and lines[-1].strip() == "```"
        ):
            text = "\n".join(lines[1:-1])
        if not text:
            raise ValueError("O agente retornou o campo resposta vazio.")
        try:
            result = json.loads(text)
        except (ValueError, RecursionError):
            raise ValueError(
                "O agente retornou conteúdo inválido: o campo resposta deve conter JSON."
            ) from None
    if not isinstance(result, dict):
        raise ValueError("O webhook deve retornar a análise em um objeto JSON no campo resposta.")

    return validate_analysis(result)


def analyze_with_agent(
    student_info: dict[str, Any],
    source_data: dict[str, Any],
    *,
    allow_local_http: bool = False,
) -> dict[str, Any]:
    endpoint = ensure_agent_configured(allow_local_http=allow_local_http)
    if not source_data:
        raise ValueError("Nenhuma fonte pública válida foi consolidada para análise.")

    headers = {
        "x-api-key": settings.iflow_api_key,
        "x-api-secret": settings.iflow_secret,
        "Accept": "application/json",
    }
    options = {
        "json": build_agent_payload(student_info, source_data),
        "timeout": (10, settings.iflow_timeout_seconds),
        "allow_redirects": False,
        "stream": True,
    }
    try:
        if endpoint.scheme == "http":
            response = _post_local_agent(endpoint, headers, options)
        else:
            response = requests.post(endpoint.geturl(), headers=headers, **options)
    except requests.Timeout:
        raise RuntimeError(
            "O agente excedeu o tempo de espera. Confira a execução no iFlow antes de tentar novamente."
        ) from None
    except requests.exceptions.SSLError:
        raise AnalysisServiceError(
            "O certificado HTTPS do agente não pôde ser validado.",
            ANALYSIS_UNAVAILABLE,
        ) from None
    except requests.RequestException:
        raise AnalysisServiceError(
            "Não foi possível conectar ao webhook do agente.",
            "O serviço de análise está inacessível. Tente novamente em alguns minutos.",
        ) from None

    if not 200 <= response.status_code < 300:
        response.close()
    if response.status_code in {401, 403}:
        raise AnalysisServiceError(
            "O webhook recusou a autenticação. Confira IFLOW_API_KEY e IFLOW_SECRET no .env.",
            ANALYSIS_UNAVAILABLE,
        )
    if response.status_code == 429:
        raise RuntimeError(
            "O agente atingiu o limite de requisições. Aguarde antes de tentar novamente."
        )
    if not 200 <= response.status_code < 300:
        raise RuntimeError(
            f"O webhook do agente retornou HTTP {response.status_code}. Confira a execução no iFlow."
        )
    return _parse_agent_response(response)
