import sys
from flask import Flask
from config import settings
from backend.routes.pages_routes import pages_bp
from backend.routes.analises_routes import analises_bp
from backend.routes.alunos_routes import alunos_bp
from backend.routes.relatorios_routes import relatorios_bp


def ensure_utf8_output() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            if getattr(stream, "encoding", None) and stream.encoding.lower() != "utf-8":
                stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def create_app() -> Flask:
    ensure_utf8_output()
    app = Flask(__name__)
    app.config["SECRET_KEY"] = settings.secret_key

    app.register_blueprint(pages_bp)
    app.register_blueprint(analises_bp, url_prefix="/api")
    app.register_blueprint(alunos_bp, url_prefix="/api")
    app.register_blueprint(relatorios_bp, url_prefix="/api")

    @app.get("/health")
    def health():
        return {
            "status": "ok",
            "app": "Trajetto",
            "storage": "supabase" if settings.supabase_enabled else "local-json",
            "openai": "enabled" if settings.openai_enabled else "mock-or-disabled",
        }

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=settings.debug, use_reloader=False, port=settings.port)
