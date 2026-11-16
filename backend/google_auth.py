"""Login OpenID Connect: código de autorização, PKCE e identidade validada no servidor."""

import base64
import hashlib
import hmac
import secrets
import time
from functools import partial
from urllib.parse import urlencode

import requests
from flask import Blueprint, current_app, jsonify, redirect, request, session
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request
from google.oauth2 import id_token

from backend.auth import AccessError, start_session, store

google_bp = Blueprint("google_auth", __name__)
AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def callback_uri():
    # A origem é configurada; cabeçalhos Host/Forwarded não controlam o destino OAuth.
    return current_app.config["PUBLIC_ORIGIN"] + "/api/auth/google/callback"


@google_bp.post("/auth/google/start")
def start_google():
    config = current_app.config
    if not config["GOOGLE_CLIENT_ID"] or not config["GOOGLE_CLIENT_SECRET"]:
        current_app.logger.warning("Login Google indisponível por falta de credenciais OAuth.")
        raise AccessError("O acesso com Google está indisponível no momento.", 503)
    if not store().has_owner() and not config["GOOGLE_OWNER_EMAIL"]:
        current_app.logger.warning("Login Google indisponível por falta de conta proprietária.")
        raise AccessError("O acesso com Google está indisponível no momento.", 503)
    store().rate_limit("google-start:" + (request.remote_addr or "unknown"))
    state, nonce, verifier, browser = (secrets.token_urlsafe(32) for _ in range(4))
    now = int(time.time())
    with store().connection() as db:
        db.execute("DELETE FROM oauth_transactions WHERE expires_at < ?", (now,))
        if session.get("oauth_browser"):
            db.execute(
                "DELETE FROM oauth_transactions WHERE browser_hash=?",
                (digest(session["oauth_browser"]),),
            )
        db.execute(
            "INSERT INTO oauth_transactions VALUES (?,?,?,?,?)",
            (digest(state), digest(browser), nonce, verifier, now + 300),
        )
    session["oauth_browser"] = browser
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    )
    query = urlencode(
        {
            "client_id": config["GOOGLE_CLIENT_ID"],
            "redirect_uri": callback_uri(),
            "response_type": "code",
            "scope": "openid email profile",
            "state": state,
            "nonce": nonce,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "prompt": "select_account",
        }
    )
    return jsonify(authorization_url=AUTHORIZE_URL + "?" + query)


def consume_transaction():
    state = request.args.get("state", "")
    browser = session.get("oauth_browser", "")
    if not state or len(state) > 200 or not browser:
        raise AccessError("Reinicie o acesso com Google.", 403)
    with store().connection() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            "SELECT * FROM oauth_transactions WHERE state_hash=?", (digest(state),)
        ).fetchone()
        if not row or not hmac.compare_digest(row["browser_hash"], digest(browser)):
            raise AccessError("Reinicie o acesso com Google.", 403)
        # O consumo ocorre antes da troca do código, inclusive quando o provedor falha.
        db.execute("DELETE FROM oauth_transactions WHERE state_hash=?", (digest(state),))
    session.pop("oauth_browser", None)
    if row["expires_at"] <= int(time.time()):
        raise AccessError("Reinicie o acesso com Google.", 403)
    return row


@google_bp.get("/auth/google/callback")
def google_callback():
    try:
        transaction = consume_transaction()
    except AccessError:
        return redirect("/?auth_error=expired", 303)
    try:
        if request.args.get("error"):
            return redirect("/?auth_error=cancelled", 303)
        code = request.args.get("code", "")
        if not code or len(code) > 4096:
            raise ValueError("Código de acesso inválido.")
        response = requests.post(
            TOKEN_URL,
            data={
                "code": code,
                "client_id": current_app.config["GOOGLE_CLIENT_ID"],
                "client_secret": current_app.config["GOOGLE_CLIENT_SECRET"],
                "redirect_uri": callback_uri(),
                "grant_type": "authorization_code",
                "code_verifier": transaction["verifier"],
            },
            timeout=(5, 15),
            allow_redirects=False,
        )
        if response.status_code != 200:
            raise ValueError("Falha na troca do código OAuth")
        payload = response.json()
        if not isinstance(payload, dict):
            raise ValueError("Resposta de identidade inválida")
        token = payload.get("id_token")
        if not isinstance(token, str) or len(token) > 16384:
            raise ValueError("Identidade ausente")
        claims = id_token.verify_oauth2_token(
            token, partial(Request(), timeout=10), current_app.config["GOOGLE_CLIENT_ID"]
        )
        if (
            claims.get("iss") not in {"accounts.google.com", "https://accounts.google.com"}
            or claims.get("aud") != current_app.config["GOOGLE_CLIENT_ID"]
            or claims.get("azp", current_app.config["GOOGLE_CLIENT_ID"])
            != current_app.config["GOOGLE_CLIENT_ID"]
            or not isinstance(claims.get("nonce"), str)
            or not hmac.compare_digest(claims["nonce"].encode(), transaction["nonce"].encode())
        ):
            raise ValueError("Identidade incompatível com a transação")
        user_id = store().google_identity(claims, current_app.config["GOOGLE_OWNER_EMAIL"])
        start_session(user_id)
        return redirect("/#/relatorios", 303)
    except AccessError:
        return redirect("/?auth_error=access_denied", 303)
    except (ValueError, requests.RequestException, GoogleAuthError):
        # Tokens, códigos, claims e respostas do Google nunca são registrados em logs.
        current_app.logger.warning("Autenticação Google recusada ou provedor indisponível")
        return redirect("/?auth_error=provider", 303)
