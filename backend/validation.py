"""Validação dos dados de entrada antes de iniciar integrações externas."""

import re
from typing import Any
from urllib.parse import urlsplit

from backend.analysis import ANALYSIS_JSON_SCHEMA
from backend.auth import AccessError


def validate_analysis_input(data):
    if not isinstance(data, dict):
        raise AccessError("Informe os dados do egresso em um objeto válido.")
    for field, maximum in {
        "student_name": 120,
        "student_email": 254,
        "course": 200,
        "graduation_year": 4,
    }.items():
        value = data.get(field, "")
        if not isinstance(value, str) or len(value) > maximum or any(ord(c) < 32 for c in value):
            raise AccessError("Confira o tamanho e o formato dos dados do egresso.")
    year = data.get("graduation_year")
    if year and not re.fullmatch(r"(?:19|20)\d{2}", year):
        raise AccessError("Informe um ano de formação válido.")
    networks = data.get("network_urls") or {}
    extra = data.get("additional_networks") or []
    if (
        not isinstance(networks, dict)
        or not isinstance(extra, list)
        or len(networks) + len(extra) > 10
    ):
        raise AccessError("Informe até dez fontes com nome e link válidos.")
    pairs = [
        ("LinkedIn", data.get("linkedin_url")),
        ("Lattes", data.get("lattes_url")),
        *networks.items(),
    ]
    for item in extra:
        if not isinstance(item, dict):
            raise AccessError("Confira as fontes adicionais.")
        pairs.append((item.get("name"), item.get("url")))
    domains = {
        "linkedin": {"linkedin.com", "www.linkedin.com", "br.linkedin.com"},
        "lattes": {"lattes.cnpq.br"},
        "github": {"github.com", "www.github.com"},
        "orcid": {"orcid.org", "www.orcid.org"},
    }
    for source, url in pairs:
        if url in (None, ""):
            continue
        if (
            not isinstance(source, str)
            or not 1 <= len(source) <= 80
            or not isinstance(url, str)
            or len(url) > 2048
        ):
            raise AccessError("Confira o nome e o endereço das fontes.")
        source_key = source.strip().casefold()
        if not source_key or any(ord(character) < 32 for character in source):
            raise AccessError("Confira o nome e o endereço das fontes.")
        shorthand = {
            "linkedin": r"[A-Za-z0-9_-]{1,100}",
            "lattes": r"\d{16}",
            "github": r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})",
            "orcid": r"\d{4}-\d{4}-\d{4}-[\dXx]{4}",
        }.get(source_key)
        if shorthand and re.fullmatch(shorthand, url):
            continue
        try:
            parsed = urlsplit(url)
            port = parsed.port
        except ValueError:
            raise AccessError("Informe um endereço válido para cada fonte.") from None
        allowed = domains.get(source_key)
        if (
            parsed.scheme not in {"https", "http"}
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or port not in {None, 80, 443}
            or any(ord(c) <= 32 for c in url)
            or "\\" in url
            or (allowed and parsed.hostname not in allowed)
        ):
            raise AccessError("Use o endereço público oficial de cada perfil informado.")


def _validate_report_field(value: Any, schema: dict[str, Any]) -> None:
    # Relatórios anteriores podem omitir campos ou usar null. Quando presentes,
    # seus tipos devem continuar seguros para a tabela, os gráficos e o PDF.
    if value is None:
        return
    expected = schema.get("type")
    valid = {
        "string": isinstance(value, str) and len(value) <= 100_000,
        "integer": isinstance(value, int) and not isinstance(value, bool),
        "array": isinstance(value, list) and len(value) <= 5_000,
        "object": isinstance(value, dict),
    }.get(expected, False)
    if not valid:
        raise ValueError("Confira o formato dos campos do relatório antes de salvar.")
    if expected == "array":
        for item in value:
            if item is None:
                raise ValueError("Confira os itens do relatório antes de salvar.")
            _validate_report_field(item, schema["items"])
    elif expected == "object":
        for field, field_schema in schema.get("properties", {}).items():
            if field in value:
                _validate_report_field(value[field], field_schema)


def validate_saved_record(data: Any) -> None:
    """Valida também o salvamento direto, sem depender do formulário de análise."""
    if not isinstance(data, dict):
        raise ValueError("Informe um registro válido.")
    for field in ("student_name", "name", "student_email", "course"):
        value = data.get(field)
        if value is not None and (
            not isinstance(value, str)
            or len(value) > 254
            or any(ord(character) < 32 for character in value)
        ):
            raise ValueError("Confira o formato e o tamanho dos dados do egresso.")
    for field in ("id", "remote_id"):
        value = data.get(field)
        if value not in (None, "") and (
            isinstance(value, bool)
            or not isinstance(value, (str, int))
            or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", str(value))
        ):
            raise ValueError("Informe um identificador de registro válido.")
    year = data.get("graduation_year")
    if year not in (None, "") and (
        isinstance(year, bool)
        or not isinstance(year, (str, int))
        or not re.fullmatch(r"(?:19|20)\d{2}", str(year))
    ):
        raise ValueError("Informe um ano de formação válido.")
    for field in ("extracted_content", "raw_data", "network_urls"):
        if not isinstance(data.get(field, {}), dict):
            raise ValueError("Confira os dados da análise antes de salvar.")
    for field in ("networks", "social_networks"):
        networks = data.get(field, [])
        if (
            not isinstance(networks, list)
            or len(networks) > 10
            or any(
                not isinstance(item, str)
                or not 1 <= len(item.strip()) <= 80
                or any(ord(character) < 32 for character in item)
                for item in networks
            )
        ):
            raise ValueError("Informe até dez fontes com nomes válidos.")
    try:
        validate_analysis_input({"network_urls": data.get("network_urls", {})})
    except AccessError as exc:
        raise ValueError(str(exc)) from None
    content = data.get("extracted_content", {})
    for field, schema in ANALYSIS_JSON_SCHEMA["schema"]["properties"].items():
        if field in content:
            _validate_report_field(content[field], schema)
    if "cursos_complementares" in content:
        _validate_report_field(
            content["cursos_complementares"], {"type": "array", "items": {"type": "string"}}
        )
    if "sugestao_organizacao" in content:
        _validate_report_field(
            content["sugestao_organizacao"],
            {
                "type": "object",
                "properties": {"empresa": {"type": "string"}, "tipo": {"type": "string"}},
            },
        )
    for field in (
        "desenvolvimento_profissional",
        "registro_profissional",
        "modalidade_profissional",
        "situacao_pos_graduacao",
    ):
        if field in content:
            _validate_report_field(content[field], {"type": "string"})
