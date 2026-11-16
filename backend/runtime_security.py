"""Limites de entrada, persistência de chaves e registros seguros de diagnóstico."""

import json
import logging
import math
import os
import re
import secrets
import tempfile
import traceback
from pathlib import Path

from filelock import FileLock
from flask.json.provider import DefaultJSONProvider


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("O JSON contém campos repetidos.")
        result[key] = value
    return result


def _reject_constant(_value):
    raise ValueError("O JSON contém um número inválido.")


class StrictJSONProvider(DefaultJSONProvider):
    """Recusa representações ambíguas e limita a estrutura antes da regra de negócio."""

    def loads(self, value, **kwargs):
        kwargs.update(object_pairs_hook=_unique_object, parse_constant=_reject_constant)
        try:
            result = json.loads(value, **kwargs)
        except (RecursionError, OverflowError):
            raise ValueError("O JSON excede os limites de estrutura.") from None
        pending = [(result, 0)]
        nodes = 0
        while pending:
            item, depth = pending.pop()
            nodes += 1
            if depth > 32 or nodes > 100_000:
                raise ValueError("O JSON excede os limites de estrutura.")
            if isinstance(item, (dict, list)) and nodes + len(pending) + len(item) > 100_000:
                raise ValueError("O JSON excede os limites de estrutura.")
            if isinstance(item, dict):
                pending.extend((child, depth + 1) for child in item.values())
            elif isinstance(item, list):
                pending.extend((child, depth + 1) for child in item)
            elif isinstance(item, float) and not math.isfinite(item):
                raise ValueError("O JSON contém um número inválido.")
        return result


def persistent_session_secret(directory: Path) -> str:
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / ".session-secret"
    # O bloqueio cobre criação e leitura, inclusive entre processos iniciados juntos.
    with FileLock(str(target) + ".lock", timeout=15):
        if target.exists():
            value = target.read_text(encoding="utf-8").strip()
            if len(value) < 32:
                raise ValueError("A chave de sessão persistida é inválida.")
            return value
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=directory, delete=False
            ) as output:
                temporary = Path(output.name)
                value = secrets.token_urlsafe(48)
                output.write(value)
                output.flush()
                os.fsync(output.fileno())
            os.replace(temporary, target)
            return value
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)


class SafeDiagnosticFilter(logging.Filter):
    def __init__(self, private_values=()):
        super().__init__()
        self.private_values = sorted(
            {str(value) for value in private_values if value}, key=len, reverse=True
        )

    def filter(self, record):
        message = record.getMessage()
        for value in self.private_values:
            message = message.replace(value, "[redigido]")
        message = re.sub(r"(/api/auth/google/callback)\?[^\s\"']*", r"\1?[redigido]", message)
        message = re.sub(
            r"(?i)(authorization[=:]\s*)(?:bearer|basic)\s+[^\s,;]+",
            r"\1[redigido]",
            message,
        )
        message = re.sub(
            r"(?i)(authorization[=:]\s*|bearer\s+|(?:api[_-]?key|secret|token|password)[=:]\s*)"
            r"[^\s,;]+",
            r"\1[redigido]",
            message,
        )
        # Mensagens de exceções de terceiros podem conter URLs, credenciais e dados pessoais.
        # Conservamos o tipo e a localização da falha sem serializar essas mensagens.
        if record.exc_info:
            exception_type, _, trace = record.exc_info
            frames = traceback.extract_tb(trace) if trace else []
            locations = " > ".join(
                f"{Path(frame.filename).name}:{frame.lineno}" for frame in frames
            )
            message += f" [{exception_type.__name__}; {locations}]"
            record.exc_info = None
            record.exc_text = None
        record.msg = message.replace("\r", "\\r").replace("\n", "\\n")
        record.args = ()
        return True


def init_safe_diagnostics(app, private_values=()):
    private_values = (
        *private_values,
        app.config.get("SECRET_KEY"),
        app.config.get("GOOGLE_CLIENT_SECRET"),
    )
    diagnostic_filter = SafeDiagnosticFilter(private_values)
    names = {"backend", "werkzeug", app.logger.name}
    names.update(name for name in logging.root.manager.loggerDict if name.startswith("backend."))
    for name in names:
        logger = logging.getLogger(name)
        for previous in list(logger.filters):
            if isinstance(previous, SafeDiagnosticFilter):
                logger.removeFilter(previous)
        logger.addFilter(diagnostic_filter)
