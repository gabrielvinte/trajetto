"""Publicação HTTPS do Trajetto em um endereço específico da rede local."""

import argparse
import asyncio
import re
import socket
from datetime import UTC, datetime
from ipaddress import IPv4Address, ip_network
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import serialization
from hypercorn.asyncio import serve
from hypercorn.config import Config
from hypercorn.middleware import AsyncioWSGIMiddleware

from backend import create_app

PRIVATE_NETWORKS = tuple(
    ip_network(value)
    for value in (
        "10.0.0.0/8",
        "172.16.0.0/12",
        "192.168.0.0/16",
        "127.0.0.0/8",
    )
)


def normalize_hostname(value: str) -> str:
    hostname = value.strip().lower().rstrip(".")
    labels = hostname.split(".")
    if (
        len(hostname) > 253
        or len(labels) < 2
        or not re.fullmatch(r"[a-z][a-z0-9-]*", labels[-1])
        or any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in labels)
        or labels[-1] in {"local", "lan", "internal", "invalid", "localhost", "test"}
    ):
        raise ValueError("Informe o nome DNS fornecido pelo TI, sem https://, porta ou caminho.")
    return hostname


def validate_certificate(hostname: str, certfile: Path, keyfile: Path) -> None:
    try:
        certificate = x509.load_pem_x509_certificate(certfile.read_bytes())
        private_key = serialization.load_pem_private_key(keyfile.read_bytes(), password=None)
        names = certificate.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    except (OSError, ValueError, TypeError, x509.ExtensionNotFound):
        raise ValueError(
            "Forneça certificado e chave PEM legíveis, com SAN e chave disponível para o servidor."
        ) from None
    now = datetime.now(UTC)
    if not certificate.not_valid_before_utc <= now < certificate.not_valid_after_utc:
        raise ValueError("O certificado ainda não é válido ou está vencido.")
    matches = any(
        hostname == name.lower()
        or (
            name.startswith("*.")
            and hostname.endswith(name[1:].lower())
            and hostname.count(".") == name.count(".")
        )
        for name in names.get_values_for_type(x509.DNSName)
    )
    if not matches:
        raise ValueError("O certificado não corresponde ao nome DNS informado.")
    public_format = (serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    if certificate.public_key().public_bytes(
        *public_format
    ) != private_key.public_key().public_bytes(*public_format):
        raise ValueError("A chave privada não corresponde ao certificado.")


def build_configuration(hostname: str, bind: str, port: int, certfile: Path, keyfile: Path):
    hostname = normalize_hostname(hostname)
    try:
        address = IPv4Address(bind)
    except ValueError:
        raise ValueError("Informe o IPv4 local deste computador.") from None
    if not any(address in network for network in PRIVATE_NETWORKS):
        raise ValueError(
            "A publicação local exige um IPv4 privado específico; não use 0.0.0.0 ou IP público."
        )
    if not 1 <= port <= 65535:
        raise ValueError("Informe uma porta entre 1 e 65535.")
    certfile, keyfile = certfile.resolve(), keyfile.resolve()
    validate_certificate(hostname, certfile, keyfile)
    origin = f"https://{hostname}" + (f":{port}" if port != 443 else "")
    config = Config()
    config.bind = [f"{address}:{port}"]
    config.certfile, config.keyfile = str(certfile), str(keyfile)
    config.workers = 1
    config.accesslog = None  # O callback OAuth contém códigos que não devem ir para logs de acesso.
    config.ssl_handshake_timeout = 15
    config.read_timeout = 30
    config.alpn_protocols = ["http/1.1"]
    config.create_ssl_context()
    return origin, config


def create_network_app(origin: str, **overrides):
    return create_app(
        {
            **overrides,
            "APP_ENV": "production",
            "DEBUG": False,
            "PUBLIC_ORIGIN": origin,
            "SESSION_COOKIE_SECURE": True,
        }
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hostname", required=True, help="Nome DNS interno fornecido pelo TI.")
    parser.add_argument("--bind", default="127.0.0.1", help="IPv4 deste computador na rede local.")
    parser.add_argument("--port", type=int, default=443)
    parser.add_argument(
        "--cert", type=Path, required=True, help="Certificado/cadeia PEM fornecido pelo TI."
    )
    parser.add_argument(
        "--key", type=Path, required=True, help="Chave privada PEM, armazenada localmente."
    )
    parser.add_argument("--check", action="store_true", help="Valida os arquivos sem abrir portas.")
    args = parser.parse_args()
    try:
        origin, config = build_configuration(
            args.hostname, args.bind, args.port, args.cert, args.key
        )
        if args.check:
            print(
                "Nome, validade e par de chaves conferidos. A confiança na emissora deve ser validada nos PCs."
            )
            print(f"Callback a cadastrar no Google: {origin}/api/auth/google/callback")
            return 0
        with socket.socket() as local:
            local.settimeout(1)
            if local.connect_ex(("127.0.0.1", 5000)) == 0:
                raise ValueError(
                    "Encerre a instância local da porta 5000 antes de publicar na rede."
                )
        app = create_network_app(origin)
        print(f"Endereço configurado: {origin}", flush=True)
        asyncio.run(
            serve(
                AsyncioWSGIMiddleware(app, max_body_size=app.config["MAX_CONTENT_LENGTH"]), config
            )
        )
    except (ValueError, OSError) as error:
        print(f"Não foi possível iniciar a publicação: {error}")
        return 1
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
