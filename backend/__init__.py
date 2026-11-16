import sys
from datetime import timedelta
from pathlib import Path

from flask import Flask
from werkzeug.exceptions import HTTPException

from backend.auth import init_access
from backend.google_auth import google_bp
from backend.routes.alunos_routes import alunos_bp
from backend.routes.analises_routes import analises_bp
from backend.routes.pages_routes import pages_bp
from backend.routes.relatorios_routes import relatorios_bp
from backend.runtime_security import (
    StrictJSONProvider,
    init_safe_diagnostics,
    persistent_session_secret,
)
from backend.security import init_security
from config import BASE_DIR, settings


def ensure_utf8_output() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            if getattr(stream, "encoding", None) and stream.encoding.lower() != "utf-8":
                stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def create_app(test_config=None) -> Flask:
    ensure_utf8_output()
    app = Flask(
        __name__,
        static_folder=str(BASE_DIR / "static"),
    )
    app.json = StrictJSONProvider(app)
    app.config["SECRET_KEY"] = settings.secret_key
    app.config.update(
        DEBUG=settings.debug,
        AUTH_DB_PATH=settings.auth_database_path,
        APP_ENV=settings.environment,
        PUBLIC_ORIGIN=settings.public_origin,
        GOOGLE_CLIENT_ID=settings.google_client_id,
        GOOGLE_CLIENT_SECRET=settings.google_client_secret,
        GOOGLE_OWNER_EMAIL=settings.google_owner_email,
        SESSION_HOURS=settings.session_hours,
        PERMANENT_SESSION_LIFETIME=timedelta(hours=settings.session_hours),
        SESSION_COOKIE_NAME="trajetto_session",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=settings.secure_cookies,
        MAX_CONTENT_LENGTH=8 * 1024 * 1024,
        MAX_FORM_MEMORY_SIZE=64 * 1024,
        MAX_FORM_PARTS=20,
    )
    if test_config:
        app.config.update(test_config)
    # A assinatura da sessão deve continuar válida entre reinícios, sem uma chave padrão pública.
    if not app.testing and (
        not app.config["SECRET_KEY"]
        or app.config["SECRET_KEY"] in {"trajetto-dev-secret-key", "troque-esta-chave"}
    ):
        app.config["SECRET_KEY"] = persistent_session_secret(
            Path(app.config["AUTH_DB_PATH"]).parent
        )
    if not app.config["SECRET_KEY"] or len(app.config["SECRET_KEY"]) < 32 and not app.testing:
        raise ValueError("FLASK_SECRET_KEY deve ter pelo menos 32 caracteres aleatórios.")
    init_safe_diagnostics(
        app,
        (
            settings.supabase_key,
            settings.iflow_api_key,
            settings.iflow_secret,
            settings.linkdapi_key,
            settings.github_token,
            settings.orcid_access_token,
        ),
    )
    init_security(app)
    init_access(app)
    app.register_blueprint(google_bp, url_prefix="/api")

    app.register_blueprint(pages_bp)
    app.register_blueprint(analises_bp, url_prefix="/api")
    app.register_blueprint(alunos_bp, url_prefix="/api")
    app.register_blueprint(relatorios_bp, url_prefix="/api")

    @app.errorhandler(Exception)
    def unexpected_error(error):
        from flask import jsonify

        if isinstance(error, HTTPException):
            status = error.code or 500
            message = (
                "Esta página não foi encontrada."
                if status == 404
                else "Não foi possível processar a solicitação. Confira os dados e tente novamente."
            )
        else:
            app.logger.exception("Falha inesperada ao atender uma solicitação")
            status = 500
            message = "Não foi possível concluir a solicitação. Tente novamente em instantes."
        return jsonify(success=False, message=message), status

    @app.get("/health")
    def health():
        return {
            "status": "ok",
            "app": "Trajetto",
        }

    return app
