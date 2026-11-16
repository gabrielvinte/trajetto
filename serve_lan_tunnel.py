"""Permite testar o Trajetto de outro PC usando o callback local do Google."""

import argparse
import asyncio
import hmac
import secrets
import socket
from ipaddress import IPv4Address
from pathlib import Path

import asyncssh
from hypercorn.asyncio import serve
from hypercorn.config import Config
from hypercorn.middleware import AsyncioWSGIMiddleware

from backend import create_app
from config import DATA_DIR, settings
from serve_lan import PRIVATE_NETWORKS

LOCAL_HOST = "127.0.0.1"
LOCAL_PORT = 5000
LOCAL_ORIGIN = f"http://{LOCAL_HOST}:{LOCAL_PORT}"
TUNNEL_USER = "trajetto"


class TunnelServer(asyncssh.SSHServer):
    def __init__(self, password: str, app_port: int, client_key: asyncssh.SSHKey | None):
        self.password = password.encode("utf-8")
        self.app_port = app_port
        self.client_key = client_key

    def password_auth_supported(self) -> bool:
        return self.client_key is None

    def validate_password(self, username: str, password: str) -> bool:
        return (
            self.client_key is None
            and username == TUNNEL_USER
            and hmac.compare_digest(self.password, password.encode("utf-8"))
        )

    def public_key_auth_supported(self) -> bool:
        return self.client_key is not None

    def validate_public_key(self, username: str, key: asyncssh.SSHKey) -> bool:
        return username == TUNNEL_USER and key == self.client_key

    def connection_requested(self, dest_host, dest_port, orig_host, orig_port) -> bool:
        # O túnel encaminha exclusivamente para o servidor local do Trajetto.
        return dest_host == LOCAL_HOST and dest_port == self.app_port


def host_key(path: Path) -> asyncssh.SSHKey:
    if path.is_file():
        return asyncssh.read_private_key(path)
    key = asyncssh.generate_private_key("ssh-ed25519")
    with path.open("xb") as file:
        file.write(key.export_private_key("openssh"))
    return key


async def listen_tunnel(
    bind: str,
    port: int,
    key: asyncssh.SSHKey,
    password: str,
    app_port: int,
    *,
    client_key: asyncssh.SSHKey | None = None,
) -> asyncssh.SSHAcceptor:
    return await asyncssh.listen(
        bind,
        port,
        server_factory=lambda: TunnelServer(password, app_port, client_key),
        server_host_keys=[key],
        reuse_address=False,
        login_timeout=120,
        public_key_auth=client_key is not None,
        password_auth=client_key is None,
        kbdint_auth=False,
        agent_forwarding=False,
        x11_forwarding=False,
    )


async def run(bind: str, port: int, client_key: asyncssh.SSHKey | None = None) -> None:
    if settings.environment != "development" or settings.public_origin != LOCAL_ORIGIN:
        raise ValueError(f"O túnel requer APP_ENV=development e PUBLIC_ORIGIN={LOCAL_ORIGIN}.")
    with socket.socket() as local:
        local.settimeout(0.5)
        if local.connect_ex((LOCAL_HOST, LOCAL_PORT)) == 0:
            raise ValueError(f"Encerre o Trajetto que está em {LOCAL_ORIGIN} antes de iniciar.")

    app = create_app({"DEBUG": False})
    config = Config()
    config.bind = [f"{LOCAL_HOST}:{LOCAL_PORT}"]
    config.accesslog = None
    config.workers = 1

    key = host_key(DATA_DIR / "lan_ssh_host_key")
    password = secrets.token_urlsafe(18) if client_key is None else ""
    async with await listen_tunnel(bind, port, key, password, LOCAL_PORT, client_key=client_key):
        identity = (
            "-o IdentitiesOnly=yes -o PasswordAuthentication=no "
            '-i "$env:USERPROFILE\\.ssh\\trajetto_lan" '
            if client_key is not None
            else ""
        )
        print("No outro PC, execute:", flush=True)
        print(
            f"ssh -N -o ExitOnForwardFailure=yes {identity}-p {port} "
            f"-L {LOCAL_HOST}:{LOCAL_PORT}:{LOCAL_HOST}:{LOCAL_PORT} {TUNNEL_USER}@{bind}",
            flush=True,
        )
        print(f"Impressão digital SSH: {key.get_fingerprint()}", flush=True)
        if password:
            print(f"Senha temporária do túnel: {password}", flush=True)
        print(f"Com o túnel conectado, abra {LOCAL_ORIGIN} no outro PC.", flush=True)
        await serve(
            AsyncioWSGIMiddleware(app, max_body_size=app.config["MAX_CONTENT_LENGTH"]), config
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bind", required=True, type=IPv4Address, help="IPv4 deste PC na rede.")
    parser.add_argument("--port", type=int, default=5000, help="Porta SSH na rede local.")
    parser.add_argument("--client-key", help="Chave pública SSH do outro PC.")
    args = parser.parse_args()
    if args.bind.is_loopback or not any(args.bind in network for network in PRIVATE_NETWORKS):
        parser.error("--bind deve ser o IPv4 privado da interface de rede.")
    if not 1 <= args.port <= 65535:
        parser.error("--port deve estar entre 1 e 65535.")
    try:
        client_key = asyncssh.import_public_key(args.client_key) if args.client_key else None
    except asyncssh.KeyImportError:
        parser.error("Forneça a chave pública gerada por ssh-keygen no outro PC.")
    try:
        asyncio.run(run(str(args.bind), args.port, client_key))
    except (ValueError, OSError, asyncssh.Error) as error:
        print(f"Não foi possível iniciar o Trajetto: {error}")
        return 1
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
