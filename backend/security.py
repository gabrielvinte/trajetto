"""Políticas HTTP e validação das fronteiras de confiança da aplicação."""

from urllib.parse import SplitResult, urlsplit

from flask import request

LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}


def is_loopback_origin(origin: str) -> bool:
    return urlsplit(origin).hostname in LOOPBACK_HOSTS


def validate_origin(origin, production=False):
    message = "PUBLIC_ORIGIN deve ser uma origem HTTPS; HTTP é aceito apenas em localhost."
    try:
        parsed = urlsplit(origin)
        port = parsed.port
    except (TypeError, ValueError):
        raise ValueError(message) from None
    local = parsed.hostname in LOOPBACK_HOSTS
    if (
        not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or port == 0
        or "\\" in origin
        or any(ord(char) <= 32 for char in origin)
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
        or (parsed.scheme != "https" and not (parsed.scheme == "http" and local))
        or (production and parsed.scheme != "https")
    ):
        raise ValueError(message)
    return parsed


def is_same_origin(source: str, target: str) -> bool:
    """Compara origens completas sem aceitar formas ambíguas ou exceções do parser."""

    def components(value):
        if not isinstance(value, str) or "\\" in value or any(ord(char) <= 32 for char in value):
            raise ValueError("Origem inválida")
        parsed = urlsplit(value)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
            or parsed.port == 0
        ):
            raise ValueError("Origem inválida")
        return (
            parsed.scheme,
            parsed.hostname,
            parsed.port or (443 if parsed.scheme == "https" else 80),
        )

    try:
        return components(source) == components(target)
    except (TypeError, ValueError):
        return False


def validate_agent_endpoint(url: str, *, allow_http: bool = False) -> SplitResult:
    message = "Configure uma URL HTTPS válida para transmitir dados e credenciais ao agente."
    try:
        parsed = urlsplit(url)
        port = parsed.port
    except ValueError:
        raise RuntimeError(message) from None
    if (
        (parsed.scheme != "https" and not (allow_http and parsed.scheme == "http"))
        or not parsed.hostname
        or parsed.username is not None
        or parsed.fragment
        or port == 0
        or "\\" in url
        or any(ord(char) <= 32 for char in url)
    ):
        raise RuntimeError(message)
    return parsed


def init_security(app):
    if app.config["APP_ENV"] not in {"development", "production"}:
        raise ValueError("APP_ENV deve ser development ou production.")
    production = app.config["APP_ENV"] == "production"
    origin = validate_origin(app.config["PUBLIC_ORIGIN"], production)
    if production and (app.debug or not app.config["SESSION_COOKIE_SECURE"]):
        raise ValueError("Produção exige depuração desativada e SESSION_COOKIE_SECURE=true.")
    if not app.config.get("TRUSTED_HOSTS"):
        app.config["TRUSTED_HOSTS"] = (
            [origin.hostname] if production else [origin.hostname, "localhost", "127.0.0.1"]
        )

    @app.after_request
    def security_headers(response):
        response.headers.update(
            {
                "X-Content-Type-Options": "nosniff",
                "X-Frame-Options": "DENY",
                "Referrer-Policy": "no-referrer",
                "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
                "Cross-Origin-Opener-Policy": "same-origin",
                "Content-Security-Policy": (
                    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                    "img-src 'self' data:; font-src 'self'; connect-src 'self'; "
                    "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
                ),
            }
        )
        if production:
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        # A política acompanha o endpoint mesmo quando ele ganha um alias fora de /api.
        if (
            request.endpoint != "static"
            or response.mimetype == "text/html"
            or response.status_code >= 400
        ):
            response.headers["Cache-Control"] = "no-store"
        return response
