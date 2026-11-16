"""Administração local de acesso; não fornece um método alternativo de login."""

import argparse

from backend.auth import AccessError, AccessStore, identity
from config import settings


def main():
    parser = argparse.ArgumentParser(description="Administração local do Trajetto.")
    parser.add_argument("command", choices=["authorize-owner", "rebind-owner"])
    parser.add_argument("--email", default=settings.google_owner_email)
    parser.add_argument("--name", default="Proprietário Trajetto")
    args = parser.parse_args()
    store = AccessStore(settings.auth_database_path)
    try:
        name, email = identity({"name": args.name, "email": args.email})
        if args.command == "authorize-owner":
            store.provision_owner(name, email)
        else:
            with store.connection() as db:
                db.execute("BEGIN IMMEDIATE")
                owner = db.execute("SELECT * FROM users WHERE role_id='owner'").fetchone()
                if not owner:
                    raise AccessError("Não há proprietário para recuperar. Use authorize-owner.")
                if db.execute(
                    "SELECT 1 FROM users WHERE email=? AND id<>?", (email, owner["id"])
                ).fetchone():
                    raise AccessError("Este e-mail já está autorizado para outra conta.")
                db.execute("DELETE FROM sessions WHERE user_id=?", (owner["id"],))
                db.execute(
                    "UPDATE users SET name=?,email=?,google_subject=NULL WHERE id=?",
                    (name, email, owner["id"]),
                )
                store.audit(
                    db, "Responsável pela instalação", "Vínculo do proprietário redefinido", email
                )
    except AccessError as error:
        print(error)
        return 1
    print("Conta proprietária autorizada. Entre com a conta Google informada.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
