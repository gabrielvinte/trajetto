import hashlib
import hmac
import re
import secrets
import sqlite3
import time
import uuid
from contextlib import contextmanager
from functools import wraps
from pathlib import Path

from flask import Blueprint, current_app, g, jsonify, request, session

from backend.security import is_same_origin

PERMISSIONS = {
    "students.read": "Consultar a base de egressos",
    "students.write": "Salvar e atualizar egressos",
    "students.delete": "Excluir egressos",
    "analysis.run": "Realizar análises",
    "reports.read": "Consultar relatórios",
    "reports.export": "Exportar relatórios",
    "users.manage": "Gerenciar usuários",
    "roles.manage": "Gerenciar cargos",
}
MANAGEMENT = {"users.manage", "roles.manage"}
DEFAULT_ROLES = {
    "owner": ("Proprietário", list(PERMISSIONS)),
    "admin": ("Administrador", [p for p in PERMISSIONS if p not in MANAGEMENT]),
    "analyst": (
        "Analista",
        ["students.read", "students.write", "analysis.run", "reports.read", "reports.export"],
    ),
    "viewer": ("Consulta", ["students.read", "reports.read"]),
}

# Políticas por endpoint, nunca pelo prefixo da URL ou por um blueprint inteiro.
# Rotas novas, inclusive aliases fora de /api, ficam fechadas até serem revisadas.
PUBLIC_ENDPOINTS = frozenset(
    {
        "static",
        "pages.index",
        "health",
        "auth.get_session",
        "google_auth.start_google",
        "google_auth.google_callback",
    }
)
ENDPOINT_PERMISSIONS = {
    "auth.logout": (),
    "auth.users": ("users.manage",),
    "auth.create_user": ("users.manage",),
    "auth.update_user": ("users.manage",),
    "auth.roles": ("roles.manage",),
    "auth.create_role": ("roles.manage",),
    "auth.update_role": ("roles.manage",),
    "auth.audit": ("users.manage",),
    "alunos.get_students": ("students.read",),
    "alunos.get_student": ("students.read",),
    "alunos.get_student_pdf": ("reports.export", "students.read"),
    "alunos.delete_student": ("students.delete",),
    "alunos.save_student": ("students.write",),
    "analises.create_analysis_route": ("analysis.run",),
    "analises.analysis_status": ("analysis.run",),
    "analises.latest_analysis_status": ("analysis.run",),
    "analises.clear_status": ("analysis.run",),
    "relatorios.get_relatorio": ("reports.read",),
    "relatorios.export_egresso_pdf": ("reports.export", "students.read"),
    "relatorios.export_relatorio_pdf": ("reports.export", "reports.read"),
}


class AccessError(ValueError):
    def __init__(self, message, status=400, code="INVALID_REQUEST"):
        super().__init__(message)
        self.status = status
        self.code = code


def identity(data):
    name = str(data.get("name") or "").strip()
    email = str(data.get("email") or "").strip().lower()
    if not 2 <= len(name) <= 120:
        raise AccessError("Informe o nome completo, com até 120 caracteres.")
    if len(email) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise AccessError("Informe um e-mail válido.")
    return name, email


class AccessStore:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS roles (
                    id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    permissions TEXT NOT NULL, protected INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY, name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE COLLATE NOCASE, google_subject TEXT,
                    role_id TEXT NOT NULL REFERENCES roles(id), active INTEGER NOT NULL DEFAULT 1,
                    created_at INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), expires_at INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS login_attempts (
                    key TEXT PRIMARY KEY, attempts INTEGER NOT NULL, started_at INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS audit (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, at INTEGER NOT NULL,
                    actor_name TEXT NOT NULL, action TEXT NOT NULL, target TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS oauth_transactions (
                    state_hash TEXT PRIMARY KEY, browser_hash TEXT NOT NULL,
                    nonce TEXT NOT NULL, verifier TEXT NOT NULL, expires_at INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS users_role ON users(role_id);
                CREATE INDEX IF NOT EXISTS sessions_user ON sessions(user_id);
            """)
            columns = {row["name"] for row in db.execute("PRAGMA table_info(users)")}
            if "google_subject" not in columns:
                db.execute("ALTER TABLE users ADD COLUMN google_subject TEXT")
            if "password_hash" in columns:
                # Credenciais locais e sessões antigas deixam de ser aceitas após a migração.
                db.execute("DELETE FROM sessions")
                db.execute("ALTER TABLE users DROP COLUMN password_hash")
                db.execute("ALTER TABLE users DROP COLUMN must_change_password")
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS users_google ON users(google_subject)")
            import json

            for key, (name, permissions) in DEFAULT_ROLES.items():
                db.execute(
                    "INSERT OR IGNORE INTO roles VALUES (?, ?, ?, ?)",
                    (key, name, json.dumps(permissions), key == "owner"),
                )

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def has_owner(self):
        with self.connection() as db:
            return db.execute("SELECT 1 FROM users WHERE role_id='owner'").fetchone() is not None

    @staticmethod
    def public_user(row):
        import json

        return {
            "id": row["id"],
            "name": row["name"],
            "email": row["email"],
            "role_id": row["role_id"],
            "role_name": row["role_name"],
            "is_owner": row["role_id"] == "owner",
            "active": bool(row["active"]),
            "auth_provider": "google",
            "google_connected": bool(row["google_subject"]),
            "permissions": list(PERMISSIONS)
            if row["role_id"] == "owner"
            else [
                permission
                for permission in json.loads(row["permissions"])
                if permission in PERMISSIONS and permission not in MANAGEMENT
            ],
        }

    def user(self, user_id):
        with self.connection() as db:
            row = db.execute(
                "SELECT u.*, r.name role_name, r.permissions FROM users u JOIN roles r ON r.id=u.role_id WHERE u.id=?",
                (user_id,),
            ).fetchone()
        return self.public_user(row) if row else None

    @staticmethod
    def audit(db, actor, action, target):
        db.execute(
            "INSERT INTO audit(at,actor_name,action,target) VALUES (?,?,?,?)",
            (int(time.time()), actor, action, target),
        )

    def provision_owner(self, name, email):
        name, email = identity({"name": name, "email": email})
        user_id = str(uuid.uuid4())
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM users WHERE role_id='owner'").fetchone():
                raise AccessError("O proprietário já está cadastrado.", 409)
            try:
                db.execute(
                    "INSERT INTO users(id,name,email,role_id,active,created_at) "
                    "VALUES (?,?,?,'owner',1,?)",
                    (user_id, name, email, int(time.time())),
                )
            except sqlite3.IntegrityError:
                raise AccessError("Este e-mail já pertence a uma conta.", 409) from None
            self.audit(db, "Responsável pela instalação", "Proprietário autorizado", email)
        return user_id

    def rate_limit(self, key, limit=20, window=900):
        key = hashlib.sha256(key.encode()).hexdigest()
        now = int(time.time())
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM login_attempts WHERE started_at < ?", (now - 86400,))
            db.execute(
                "DELETE FROM login_attempts WHERE key=? AND started_at<=?", (key, now - window)
            )
            row = db.execute("SELECT attempts FROM login_attempts WHERE key=?", (key,)).fetchone()
            if row and row["attempts"] >= limit:
                raise AccessError("Muitas tentativas de acesso. Aguarde 15 minutos.", 429)
            db.execute(
                "INSERT INTO login_attempts VALUES (?,1,?) "
                "ON CONFLICT(key) DO UPDATE SET attempts=attempts+1",
                (key, now),
            )

    def google_identity(self, claims, owner_email=""):
        email = str(claims.get("email") or "").strip().lower()
        subject = claims.get("sub")
        # E-mails externos sem Workspace podem ter mudado de titular fora do Google.
        authoritative = email.endswith("@gmail.com") or bool(claims.get("hd"))
        if (
            claims.get("email_verified") is not True
            or not authoritative
            or not isinstance(subject, str)
            or not 1 <= len(subject) <= 255
        ):
            raise AccessError("Use uma conta Gmail ou Google Workspace com e-mail verificado.", 403)
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM users WHERE google_subject=?", (subject,)).fetchone()
            if not row:
                row = db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
                if (
                    not row
                    and owner_email
                    and hmac.compare_digest(owner_email.encode(), email.encode())
                ):
                    if not db.execute("SELECT 1 FROM users WHERE role_id='owner'").fetchone():
                        name, _ = identity({"name": claims.get("name") or email, "email": email})
                        user_id = str(uuid.uuid4())
                        db.execute(
                            "INSERT INTO users(id,name,email,role_id,active,created_at) "
                            "VALUES (?,?,?,'owner',1,?)",
                            (user_id, name, email, int(time.time())),
                        )
                        self.audit(db, name, "Proprietário autorizado", email)
                        row = db.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
            if not row or not row["active"] or row["email"].lower() != email:
                raise AccessError("Esta conta não tem acesso ao Trajetto.", 403)
            if row["google_subject"] and row["google_subject"] != subject:
                raise AccessError("Esta conta não tem acesso ao Trajetto.", 403)
            db.execute("UPDATE users SET google_subject=? WHERE id=?", (subject, row["id"]))
            self.audit(db, row["name"], "Acesso com Google", email)
            return row["id"]

    def create_session(self, user_id, hours):
        token = secrets.token_urlsafe(32)
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            user = db.execute("SELECT active FROM users WHERE id=?", (user_id,)).fetchone()
            if not user or not user["active"]:
                raise AccessError("Esta conta não possui acesso autorizado.", 403)
            db.execute("DELETE FROM sessions WHERE expires_at < ?", (int(time.time()),))
            db.execute(
                "INSERT INTO sessions VALUES (?,?,?)",
                (
                    hashlib.sha256(token.encode()).hexdigest(),
                    user_id,
                    int(time.time()) + hours * 3600,
                ),
            )
        return token

    def session_user(self, token):
        if not token:
            return None
        with self.connection() as db:
            row = db.execute(
                "SELECT user_id FROM sessions WHERE id=? AND expires_at>?",
                (hashlib.sha256(token.encode()).hexdigest(), int(time.time())),
            ).fetchone()
        user = self.user(row["user_id"]) if row else None
        return user if user and user["active"] else None

    def revoke(self, token):
        if token:
            with self.connection() as db:
                db.execute(
                    "DELETE FROM sessions WHERE id=?", (hashlib.sha256(token.encode()).hexdigest(),)
                )

    def users(self, page, page_size, query):
        with self.connection() as db:
            term = "%" + query[:120] + "%"
            total = db.execute(
                "SELECT COUNT(*) FROM users WHERE name LIKE ? OR email LIKE ?", (term, term)
            ).fetchone()[0]
            rows = db.execute(
                "SELECT u.*,r.name role_name,r.permissions FROM users u JOIN roles r ON r.id=u.role_id WHERE u.name LIKE ? OR u.email LIKE ? ORDER BY u.name,u.id LIMIT ? OFFSET ?",
                (term, term, page_size, (page - 1) * page_size),
            ).fetchall()
        return {
            "users": [self.public_user(row) for row in rows],
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": max(1, (total + page_size - 1) // page_size),
        }

    def save_user(self, actor, data, user_id=None):
        with self.connection() as db:
            # A validação e a escrita compartilham o bloqueio com vínculo Google e suspensão.
            db.execute("BEGIN IMMEDIATE")
            self.require_owner(db, actor)
            previous = (
                db.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
                if user_id
                else None
            )
            if user_id and not previous:
                raise AccessError("Usuário não encontrado.", 404)
            merged = {**dict(previous or {}), **data}
            name, email = identity(merged)
            role_id = str(merged.get("role_id") or "viewer")
            role = db.execute("SELECT * FROM roles WHERE id=?", (role_id,)).fetchone()
            if not role:
                raise AccessError("Escolha um cargo disponível.")
            if role_id == "owner" and (not previous or previous["role_id"] != "owner"):
                raise AccessError(
                    "O cargo de proprietário não pode ser atribuído a outra conta.", 403
                )
            active = merged.get("active", True)
            if not isinstance(active, (bool, int)) or active not in (True, False, 0, 1):
                raise AccessError("Informe se a conta deve ficar ativa.")
            if (
                previous
                and previous["role_id"] == "owner"
                and (role_id != "owner" or not active or email != previous["email"])
            ):
                raise AccessError(
                    "O proprietário não pode ser suspenso, rebaixado ou transferido nesta tela.",
                    403,
                )
            if "password" in data:
                raise AccessError("O acesso é realizado exclusivamente com Google.")
            if previous and previous["google_subject"] and email != previous["email"]:
                raise AccessError(
                    "O e-mail de uma conta Google vinculada não pode ser alterado.", 409
                )
            user_id = user_id or str(uuid.uuid4())
            try:
                if previous:
                    db.execute(
                        "UPDATE users SET name=?,email=?,role_id=?,active=? WHERE id=?",
                        (name, email, role_id, int(active), user_id),
                    )
                    if not active or role_id != previous["role_id"] or email != previous["email"]:
                        db.execute("DELETE FROM sessions WHERE user_id=?", (user_id,))
                else:
                    db.execute(
                        "INSERT INTO users(id,name,email,role_id,active,created_at) VALUES (?,?,?,?,?,?)",
                        (
                            user_id,
                            name,
                            email,
                            role_id,
                            int(active),
                            int(time.time()),
                        ),
                    )
            except sqlite3.IntegrityError:
                raise AccessError("Já existe uma conta com esse e-mail.", 409) from None
            self.audit(db, actor["name"], "Conta atualizada" if previous else "Conta criada", email)
        return self.user(user_id)

    @staticmethod
    def require_owner(db, actor):
        row = db.execute(
            "SELECT role_id,active FROM users WHERE id=?", (actor.get("id"),)
        ).fetchone()
        if not row or row["role_id"] != "owner" or not row["active"]:
            raise AccessError(
                "Esta ação pertence exclusivamente ao proprietário.", 403, "FORBIDDEN"
            )

    def roles(self):
        import json

        with self.connection() as db:
            rows = db.execute("SELECT * FROM roles ORDER BY protected DESC,name").fetchall()
        return [
            {
                "id": row["id"],
                "name": row["name"],
                "permissions": json.loads(row["permissions"]),
                "protected": bool(row["protected"]),
            }
            for row in rows
        ]

    def save_role(self, actor, data, role_id=None):
        import json

        name = str(data.get("name") or "").strip()
        permissions = data.get("permissions", [])
        if not 2 <= len(name) <= 80:
            raise AccessError("Informe um nome para o cargo, com até 80 caracteres.")
        if not isinstance(permissions, list) or any(
            not isinstance(p, str) or p not in PERMISSIONS or p in MANAGEMENT for p in permissions
        ):
            raise AccessError(
                "O controle de usuários e cargos pertence exclusivamente ao proprietário.", 403
            )
        permissions = list(permissions)
        if (
            "students.write" in permissions
            or "students.delete" in permissions
            or "analysis.run" in permissions
        ):
            permissions.append("students.read")
        if "reports.export" in permissions:
            permissions.append("reports.read")
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            self.require_owner(db, actor)
            previous = (
                db.execute("SELECT * FROM roles WHERE id=?", (role_id,)).fetchone()
                if role_id
                else None
            )
            if role_id and not previous:
                raise AccessError("Cargo não encontrado.", 404)
            if previous and previous["protected"]:
                raise AccessError("As permissões do proprietário não podem ser alteradas.", 403)
            try:
                if previous:
                    db.execute(
                        "UPDATE roles SET name=?,permissions=? WHERE id=?",
                        (name, json.dumps(sorted(set(permissions))), role_id),
                    )
                else:
                    role_id = str(uuid.uuid4())
                    db.execute(
                        "INSERT INTO roles VALUES (?,?,?,0)",
                        (role_id, name, json.dumps(sorted(set(permissions)))),
                    )
            except sqlite3.IntegrityError:
                raise AccessError("Já existe um cargo com esse nome.", 409) from None
            self.audit(db, actor["name"], "Cargo atualizado" if previous else "Cargo criado", name)
        return next(role for role in self.roles() if role["id"] == role_id)


auth_bp = Blueprint("auth", __name__)


def store():
    return current_app.extensions["access_store"]


def current_user():
    if not hasattr(g, "access_user"):
        g.access_user = store().session_user(session.get("access_token"))
    return g.access_user


def start_session(user_id):
    store().revoke(session.get("access_token"))
    session.clear()
    session.permanent = True
    session["access_token"] = store().create_session(user_id, current_app.config["SESSION_HOURS"])
    session["csrf_token"] = secrets.token_urlsafe(24)
    g.access_user = store().user(user_id)


def session_payload():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(24)
    return {
        "user": current_user(),
        "google_enabled": bool(
            current_app.config["GOOGLE_CLIENT_ID"] and current_app.config["GOOGLE_CLIENT_SECRET"]
        ),
        "owner_configured": store().has_owner() or bool(current_app.config["GOOGLE_OWNER_EMAIL"]),
        "csrf_token": session["csrf_token"],
    }


def require_permission(permission):
    def decorate(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            user = current_user()
            if not user:
                raise AccessError("Entre na sua conta para continuar.", 401, "LOGIN_REQUIRED")
            if not user["is_owner"] and (
                permission in MANAGEMENT or permission not in user["permissions"]
            ):
                raise AccessError(
                    "Esta ação não está disponível para o seu cargo.",
                    403,
                    "FORBIDDEN",
                )
            return fn(*args, **kwargs)

        return wrapped

    return decorate


def body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise AccessError("Confira os campos e envie novamente.")
    return data


@auth_bp.get("/auth/session")
def get_session():
    return jsonify(session_payload())


@auth_bp.post("/auth/logout")
def logout():
    store().revoke(session.get("access_token"))
    session.clear()
    g.access_user = None
    return jsonify(session_payload())


def pagination():
    try:
        page = max(1, int(request.args.get("page", 1)))
        page_size = min(100, max(1, int(request.args.get("page_size", 25))))
    except ValueError:
        raise AccessError("Escolha uma página válida.") from None
    return page, page_size


@auth_bp.get("/users")
@require_permission("users.manage")
def users():
    return jsonify(store().users(*pagination(), request.args.get("q", "")))


@auth_bp.post("/users")
@require_permission("users.manage")
def create_user():
    return jsonify(user=store().save_user(current_user(), body())), 201


@auth_bp.patch("/users/<user_id>")
@require_permission("users.manage")
def update_user(user_id):
    return jsonify(user=store().save_user(current_user(), body(), user_id))


@auth_bp.get("/roles")
@require_permission("roles.manage")
def roles():
    return jsonify(
        roles=store().roles(),
        permissions=[
            {"id": key, "label": value}
            for key, value in PERMISSIONS.items()
            if key not in MANAGEMENT
        ],
    )


@auth_bp.post("/roles")
@require_permission("roles.manage")
def create_role():
    return jsonify(role=store().save_role(current_user(), body())), 201


@auth_bp.patch("/roles/<role_id>")
@require_permission("roles.manage")
def update_role(role_id):
    return jsonify(role=store().save_role(current_user(), body(), role_id))


@auth_bp.get("/audit")
@require_permission("users.manage")
def audit():
    from datetime import UTC, datetime

    page, size = pagination()
    with store().connection() as db:
        total = db.execute("SELECT COUNT(*) FROM audit").fetchone()[0]
        rows = db.execute(
            "SELECT * FROM audit ORDER BY id DESC LIMIT ? OFFSET ?", (size, (page - 1) * size)
        ).fetchall()
    events = [
        {**dict(row), "at": datetime.fromtimestamp(row["at"], UTC).isoformat()} for row in rows
    ]
    return jsonify(
        events=events,
        total=total,
        page=page,
        page_size=size,
        total_pages=max(1, (total + size - 1) // size),
    )


def init_access(app):
    access_store = AccessStore(app.config["AUTH_DB_PATH"])
    app.extensions["access_store"] = access_store
    app.register_blueprint(auth_bp, url_prefix="/api")

    @app.errorhandler(AccessError)
    def access_error(error):
        return jsonify(success=False, message=str(error), code=error.code), error.status

    @app.before_request
    def protect_api():
        if request.routing_exception:
            return None
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            expected = session.get("csrf_token", "")
            supplied = request.headers.get("X-CSRF-Token", "")
            origin = request.headers.get("Origin")
            if request.headers.get("Sec-Fetch-Site") == "cross-site" or (
                origin and not is_same_origin(origin, request.host_url)
            ):
                raise AccessError(
                    "Não foi possível confirmar esta solicitação. Atualize a página.",
                    403,
                    "CSRF_INVALID",
                )
            if (
                not isinstance(expected, str)
                or not expected
                or len(expected) > 128
                or len(supplied) > 128
                or not expected.isascii()
                or not supplied.isascii()
                or not hmac.compare_digest(expected, supplied)
            ):
                raise AccessError(
                    "Sua sessão precisa ser atualizada. Recarregue a página e tente novamente.",
                    403,
                    "CSRF_INVALID",
                )
        if request.endpoint in PUBLIC_ENDPOINTS:
            return None
        user = current_user()
        if not user:
            raise AccessError("Entre na sua conta para continuar.", 401, "LOGIN_REQUIRED")
        required = ENDPOINT_PERMISSIONS.get(request.endpoint)
        if required is None:
            raise AccessError("Esta função não está disponível para sua conta.", 403, "FORBIDDEN")
        if not user["is_owner"] and any(
            permission in MANAGEMENT or permission not in user["permissions"]
            for permission in required
        ):
            raise AccessError(
                "Esta ação não está disponível para o seu cargo.",
                403,
                "FORBIDDEN",
            )
        return None
