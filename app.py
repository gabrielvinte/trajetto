from waitress import serve

from backend import create_app
from config import settings

app = create_app()

if __name__ == "__main__":
    print(f"Trajetto disponível em http://127.0.0.1:{settings.port}", flush=True)
    serve(
        app,
        host="127.0.0.1",
        port=settings.port,
        threads=4,
        max_request_body_size=app.config["MAX_CONTENT_LENGTH"],
        expose_tracebacks=False,
        clear_untrusted_proxy_headers=True,
    )
