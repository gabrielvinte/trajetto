"""Limites de leitura para respostas de serviços externos não confiáveis."""

import json
from typing import Any

import requests

MAX_RESPONSE_BYTES = 4 * 1024 * 1024
MAX_JSON_DEPTH = 40
MAX_JSON_VALUES = 100_000


def read_response_body(response: requests.Response) -> bytes:
    """Limita o corpo descomprimido e sempre libera a conexão, inclusive em falhas."""
    try:
        declared_size = response.headers.get("Content-Length")
        if declared_size:
            try:
                size = int(declared_size)
            except ValueError:
                raise ValueError("O serviço retornou um tamanho de resposta inválido.") from None
            if not 0 <= size <= MAX_RESPONSE_BYTES:
                raise ValueError("A resposta do serviço excedeu o limite permitido.")
        body = bytearray()
        for chunk in response.iter_content(chunk_size=16 * 1024):
            if len(body) + len(chunk) > MAX_RESPONSE_BYTES:
                raise ValueError("A resposta do serviço excedeu o limite permitido.")
            body.extend(chunk)
        return bytes(body)
    finally:
        response.close()


def read_response_json(response: requests.Response) -> Any:
    try:
        result = json.loads(read_response_body(response))
        pending = [(result, 1)]
        visited = 0
        while pending:
            value, depth = pending.pop()
            visited += 1
            if depth > MAX_JSON_DEPTH or visited + len(pending) > MAX_JSON_VALUES:
                raise ValueError("Estrutura JSON excessiva.")
            if (
                isinstance(value, (dict, list))
                and visited + len(pending) + len(value) > MAX_JSON_VALUES
            ):
                raise ValueError("Estrutura JSON excessiva.")
            if isinstance(value, dict):
                pending.extend((item, depth + 1) for item in value.values())
            elif isinstance(value, list):
                pending.extend((item, depth + 1) for item in value)
        return result
    except (UnicodeError, ValueError, RecursionError):
        raise ValueError("O serviço retornou uma resposta JSON inválida ou excessiva.") from None
