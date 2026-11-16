import {
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type ReactNode,
} from "react";
import {
  Check,
  ChevronLeft,
  ChevronRight,
  Clock3,
  LoaderCircle,
  Pencil,
  Plus,
  Search,
  Shield,
  UserCheck,
  UserRound,
  X,
} from "lucide-react";
import { authApi, publicMessage } from "../api/auth";
import type {
  AuditEvent,
  AuthUser,
  PermissionOption,
  UserRole,
  UsersResult,
} from "../types/auth";

type AccessTab = "users" | "roles" | "audit";

const requiredPermissions: Record<string, string> = {
  "students.write": "students.read",
  "students.delete": "students.read",
  "analysis.run": "students.read",
  "reports.export": "reports.read",
};

export function AccessPage({ user }: { user: AuthUser }) {
  const [tab, setTab] = useState<AccessTab>("users");
  const [users, setUsers] = useState<UsersResult | null>(null);
  const [roles, setRoles] = useState<UserRole[]>([]);
  const [permissions, setPermissions] = useState<PermissionOption[]>([]);
  const [audit, setAudit] = useState<{
    events: AuditEvent[];
    total: number;
    total_pages: number;
  } | null>(null);
  const [query, setQuery] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [auditPage, setAuditPage] = useState(1);
  const [revision, setRevision] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [userForm, setUserForm] = useState<AuthUser | "new" | null>(null);
  const [roleForm, setRoleForm] = useState<UserRole | "new" | null>(null);
  const [changing, setChanging] = useState<string | number | null>(null);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setSearch(query.trim());
      setPage(1);
    }, 300);
    return () => window.clearTimeout(timer);
  }, [query]);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    const load =
      tab === "audit"
        ? authApi.audit(auditPage).then((data) => {
            if (active) setAudit(data);
          })
        : Promise.all([authApi.users(page, search), authApi.roles()]).then(
            ([data, roleData]) => {
              if (active) {
                setUsers(data);
                setRoles(roleData.roles);
                setPermissions(roleData.permissions);
              }
            },
          );
    load
      .catch((failure) => {
        if (active)
          setError(
            publicMessage(failure instanceof Error ? failure.message : ""),
          );
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [page, search, revision, tab, auditPage]);

  async function toggleActive(person: AuthUser) {
    if (
      person.is_owner ||
      !window.confirm(
        `${person.active ? "Suspender" : "Reativar"} o acesso de ${person.name}?${person.active ? " Essa pessoa não poderá acessar o sistema enquanto estiver suspensa." : ""}`,
      )
    )
      return;
    setChanging(person.id);
    setError("");
    setNotice("");
    try {
      await authApi.updateUser(person.id, { active: !person.active });
      setNotice(person.active ? "Acesso suspenso." : "Acesso reativado.");
      setRevision((value) => value + 1);
    } catch (failure) {
      setError(publicMessage(failure instanceof Error ? failure.message : ""));
    } finally {
      setChanging(null);
    }
  }

  function saved(message: string) {
    setUserForm(null);
    setRoleForm(null);
    setNotice(message);
    setRevision((value) => value + 1);
  }

  if (!user.is_owner)
    return (
      <div className="card p-6 text-sm text-slate-600">
        Somente o proprietário pode gerenciar os acessos.
      </div>
    );

  return (
    <div>
      <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="mb-1 text-xs font-semibold uppercase tracking-widest text-blue-700">
            Administração
          </p>
          <h2 className="page-title">Usuários e cargos</h2>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-500">
            Defina quem pode entrar e quais atividades cada cargo pode realizar.
          </p>
        </div>
        {tab !== "audit" && (
          <button
            onClick={() => {
              setNotice("");
              tab === "users" ? setUserForm("new") : setRoleForm("new");
            }}
            className="inline-flex h-11 items-center gap-2 rounded-lg bg-blue-700 px-4 text-sm font-medium text-white hover:bg-blue-800"
          >
            <Plus size={17} />
            {tab === "users" ? "Adicionar usuário" : "Criar cargo"}
          </button>
        )}
      </div>
      <nav
        className="mb-5 flex gap-1 overflow-x-auto border-b border-slate-200"
        aria-label="Gerenciar acessos"
      >
        {(
          [
            { id: "users", label: "Usuários", icon: UserRound },
            { id: "roles", label: "Cargos e permissões", icon: Shield },
            { id: "audit", label: "Histórico de alterações", icon: Clock3 },
          ] as const
        ).map((item) => (
          <button
            key={item.id}
            aria-current={tab === item.id ? "page" : undefined}
            onClick={() => setTab(item.id)}
            className={`inline-flex shrink-0 items-center gap-2 border-b-2 px-4 py-3 text-sm font-medium ${tab === item.id ? "border-blue-700 text-blue-700" : "border-transparent text-slate-500 hover:text-slate-800"}`}
          >
            <item.icon size={16} />
            {item.label}
          </button>
        ))}
      </nav>
      {notice && (
        <div
          role="status"
          className="mb-4 flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800"
        >
          <Check size={17} />
          {notice}
        </div>
      )}
      {error && (
        <div
          role="alert"
          className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700"
        >
          {error}
          <button
            onClick={() => setRevision((value) => value + 1)}
            className="font-medium underline"
          >
            Tentar novamente
          </button>
        </div>
      )}
      {tab === "users" && (
        <>
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <label className="relative block w-full sm:max-w-sm">
              <Search
                size={17}
                className="absolute left-3 top-3 text-slate-400"
              />
              <input
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                aria-label="Buscar usuários"
                placeholder="Buscar por nome ou e-mail"
                className="h-11 w-full rounded-lg border border-slate-300 bg-white pl-10 pr-3 text-sm outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100"
              />
            </label>
            <span className="text-sm text-slate-500">
              {users?.total ?? 0}{" "}
              {(users?.total ?? 0) === 1 ? "usuário" : "usuários"}
            </span>
          </div>
          <div className="card overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[650px] text-left text-sm">
                <thead className="border-b border-slate-200 bg-slate-50 text-xs text-slate-500">
                  <tr>
                    <th className="px-5 py-3 font-medium">Pessoa</th>
                    <th className="px-5 py-3 font-medium">Cargo</th>
                    <th className="px-5 py-3 font-medium">Acesso</th>
                    <th className="px-5 py-3 text-right font-medium">Ações</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {loading ? (
                    <tr>
                      <td
                        colSpan={4}
                        className="p-10 text-center text-slate-500"
                      >
                        <LoaderCircle
                          size={20}
                          className="mx-auto mb-2 animate-spin"
                        />
                        Carregando usuários…
                      </td>
                    </tr>
                  ) : users?.users.length ? (
                    users.users.map((person) => (
                      <tr key={person.id} className="hover:bg-slate-50/60">
                        <td className="px-5 py-4">
                          <span className="font-medium text-slate-900">
                            {person.name}
                          </span>
                          {String(person.id) === String(user.id) && (
                            <span className="ml-2 text-xs text-slate-400">
                              Você
                            </span>
                          )}
                          <div className="mt-1 text-xs text-slate-500">
                            {person.email}
                          </div>
                        </td>
                        <td className="px-5 py-4 text-slate-600">
                          {person.role_name}
                          {person.is_owner && (
                            <div className="mt-1 text-xs text-slate-400">
                              Acesso total
                            </div>
                          )}
                        </td>
                        <td className="px-5 py-4">
                          <span
                            className={`inline-flex rounded-full px-2.5 py-1 text-xs font-medium ${person.active ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-500"}`}
                          >
                            {person.active ? "Ativo" : "Suspenso"}
                          </span>
                          {person.active && !person.google_connected && (
                            <span className="text-xs text-slate-500">
                              Aguardando primeiro acesso com Google
                            </span>
                          )}
                        </td>
                        <td className="px-5 py-4 text-right">
                          {person.is_owner ? (
                            <span className="text-xs text-slate-400">
                              Conta protegida
                            </span>
                          ) : (
                            <div className="flex justify-end gap-3">
                              <button
                                onClick={() => setUserForm(person)}
                                className="inline-flex items-center gap-1.5 text-sm font-medium text-blue-700 hover:underline"
                              >
                                <Pencil size={14} />
                                Editar
                              </button>
                              <button
                                disabled={changing === person.id}
                                onClick={() => toggleActive(person)}
                                className={`text-sm ${person.active ? "text-slate-500 hover:text-rose-700" : "font-medium text-emerald-700"} disabled:opacity-40`}
                              >
                                {changing === person.id
                                  ? "Aguarde…"
                                  : person.active
                                    ? "Suspender"
                                    : "Reativar"}
                              </button>
                            </div>
                          )}
                        </td>
                      </tr>
                    ))
                  ) : (
                    <tr>
                      <td
                        colSpan={4}
                        className="p-10 text-center text-slate-500"
                      >
                        Nenhum usuário encontrado.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
            <PageControls
              page={page}
              pages={users?.total_pages || 1}
              total={users?.total || 0}
              busy={loading}
              onChange={setPage}
            />
          </div>
        </>
      )}
      {tab === "roles" && (
        <>
          <div className="mb-5 rounded-lg border border-blue-100 bg-blue-50 px-4 py-3 text-sm leading-6 text-blue-900">
            A gestão de usuários e cargos é exclusiva do proprietário.
          </div>
          {loading ? (
            <div className="card p-10 text-center text-sm text-slate-500">
              Carregando cargos…
            </div>
          ) : (
            <div className="grid gap-4 xl:grid-cols-2">
              {roles.map((role) => (
                <section key={role.id} className="card p-5">
                  <div className="flex items-start justify-between gap-4">
                    <div className="flex items-center gap-2 font-semibold text-slate-900">
                      <Shield size={18} className="text-blue-700" />
                      {role.name}
                    </div>
                    {!role.protected && (
                      <button
                        className="text-sm font-medium text-blue-700 hover:underline"
                        onClick={() => setRoleForm(role)}
                      >
                        Editar cargo
                      </button>
                    )}
                  </div>
                  {role.protected ? (
                    <p className="mt-3 text-sm leading-6 text-slate-500">
                      Controle completo do sistema. Este cargo é reservado à
                      conta do proprietário e não pode ser atribuído a outros
                      usuários.
                    </p>
                  ) : (
                    <div className="mt-4 flex flex-wrap gap-2">
                      {role.permissions.length ? (
                        role.permissions.map((permission) => (
                          <span
                            key={permission}
                            className="rounded-md bg-slate-100 px-2.5 py-1 text-xs text-slate-600"
                          >
                            {permissions.find((item) => item.id === permission)
                              ?.label || "Permissão de acesso"}
                          </span>
                        ))
                      ) : (
                        <p className="text-sm text-slate-500">
                          Sem atividades autorizadas. Quem possui este cargo
                          pode apenas acessar a própria conta.
                        </p>
                      )}
                    </div>
                  )}
                </section>
              ))}
            </div>
          )}
        </>
      )}
      {tab === "audit" && (
        <div className="card overflow-hidden">
          <div className="border-b border-slate-100 px-5 py-4 text-sm text-slate-500">
            Registro das alterações de acesso realizadas no sistema.
          </div>
          {loading ? (
            <div className="p-10 text-center text-sm text-slate-500">
              Carregando histórico…
            </div>
          ) : audit?.events.length ? (
            <ul className="divide-y divide-slate-100">
              {audit.events.map((event) => (
                <li
                  key={event.id}
                  className="flex flex-wrap justify-between gap-3 px-5 py-4 text-sm"
                >
                  <div>
                    <div className="font-medium text-slate-800">
                      {auditLabel(event.action)}
                    </div>
                    <div className="mt-1 text-xs text-slate-500">
                      {event.actor_name || "Sistema"}
                      {event.target ? ` · ${event.target}` : ""}
                    </div>
                  </div>
                  <time className="text-xs text-slate-400">
                    {dateLabel(event.at)}
                  </time>
                </li>
              ))}
            </ul>
          ) : (
            <div className="p-10 text-center text-sm text-slate-500">
              Nenhuma alteração registrada.
            </div>
          )}
          <PageControls
            page={auditPage}
            pages={audit?.total_pages || 1}
            total={audit?.total || 0}
            busy={loading}
            onChange={setAuditPage}
          />
        </div>
      )}
      {userForm && (
        <UserForm
          person={userForm === "new" ? null : userForm}
          roles={roles.filter((role) => !role.protected)}
          onClose={() => setUserForm(null)}
          onSaved={saved}
        />
      )}
      {roleForm && (
        <RoleForm
          role={roleForm === "new" ? null : roleForm}
          permissions={permissions.filter(
            (permission) =>
              !["users.manage", "roles.manage"].includes(permission.id),
          )}
          onClose={() => setRoleForm(null)}
          onSaved={saved}
        />
      )}
    </div>
  );
}

function UserForm({
  person,
  roles,
  onClose,
  onSaved,
}: {
  person: AuthUser | null;
  roles: UserRole[];
  onClose: () => void;
  onSaved: (message: string) => void;
}) {
  const [name, setName] = useState(person?.name || "");
  const [email, setEmail] = useState(person?.email || "");
  const [roleId, setRoleId] = useState(
    String(
      person?.role_id ||
        roles.find((role) => role.name.toLowerCase().includes("consulta"))
          ?.id ||
        roles[0]?.id ||
        "",
    ),
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      const data = {
        name: name.trim(),
        email: email.trim(),
        role_id: roleId,
      };
      if (person) await authApi.updateUser(person.id, data);
      else await authApi.createUser(data);
      onSaved(
        person
          ? "Dados de acesso atualizados."
          : "Acesso autorizado. A pessoa já pode entrar com a conta Google cadastrada.",
      );
    } catch (failure) {
      setError(publicMessage(failure instanceof Error ? failure.message : ""));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog
      title={person ? "Editar usuário" : "Adicionar usuário"}
      busy={busy}
      onClose={onClose}
    >
      <form onSubmit={submit} className="space-y-4">
        <Field label="Nome">
          <input
            value={name}
            onChange={(event) => setName(event.target.value)}
            required
            maxLength={120}
            autoComplete="name"
          />
        </Field>
        <Field label="E-mail">
          <input
            type="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            required
            maxLength={254}
            autoComplete="off"
            disabled={
              Boolean(person?.google_connected) || Boolean(person?.is_owner)
            }
          />
        </Field>
        <Field label="Cargo">
          <select
            value={roleId}
            onChange={(event) => setRoleId(event.target.value)}
            required
          >
            {roles
              .filter((role) => !role.protected || person?.is_owner)
              .map((role) => (
                <option key={role.id} value={role.id}>
                  {role.name}
                </option>
              ))}
          </select>
        </Field>
        <p className="!mt-1 text-xs leading-5 text-slate-500">
          O cargo determina as atividades que esta pessoa poderá realizar.
        </p>
        <p className="rounded-lg bg-blue-50 p-3 text-xs leading-5 text-blue-800">
          Autorize o e-mail exato da conta Gmail ou Google Workspace. A pessoa
          entra com Google, sem senha local.
        </p>
        {error && (
          <div
            role="alert"
            className="rounded-lg bg-rose-50 p-3 text-sm text-rose-700"
          >
            {error}
          </div>
        )}
        <FormActions
          busy={busy}
          onClose={onClose}
          label={person ? "Salvar alterações" : "Adicionar usuário"}
        />
      </form>
    </Dialog>
  );
}

function RoleForm({
  role,
  permissions,
  onClose,
  onSaved,
}: {
  role: UserRole | null;
  permissions: PermissionOption[];
  onClose: () => void;
  onSaved: (message: string) => void;
}) {
  const [name, setName] = useState(role?.name || "");
  const [selected, setSelected] = useState(role?.permissions || []);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const data = {
        name: name.trim(),
        permissions: selected.filter((id) =>
          permissions.some((permission) => permission.id === id),
        ),
      };
      if (role) await authApi.updateRole(role.id, data);
      else await authApi.createRole(data);
      onSaved(
        "Cargo salvo. As permissões serão aplicadas aos usuários vinculados.",
      );
    } catch (failure) {
      setError(publicMessage(failure instanceof Error ? failure.message : ""));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog
      title={role ? "Editar cargo" : "Criar cargo"}
      busy={busy}
      onClose={onClose}
    >
      <form onSubmit={submit} className="space-y-5">
        <Field label="Nome do cargo">
          <input
            value={name}
            onChange={(event) => setName(event.target.value)}
            required
            maxLength={80}
            placeholder="Ex.: Coordenação de curso"
          />
        </Field>
        <fieldset>
          <legend className="mb-3 text-sm font-medium text-slate-700">
            Atividades permitidas
          </legend>
          <div className="space-y-2">
            {permissions.map((permission) => (
              <label
                key={permission.id}
                className="flex cursor-pointer items-start gap-3 rounded-lg border border-slate-200 px-3 py-3 hover:bg-slate-50"
              >
                <input
                  type="checkbox"
                  checked={selected.includes(permission.id)}
                  disabled={selected.some(
                    (id) => requiredPermissions[id] === permission.id,
                  )}
                  onChange={(event) =>
                    setSelected((current) =>
                      event.target.checked
                        ? [
                            ...new Set(
                              [
                                ...current,
                                permission.id,
                                requiredPermissions[permission.id],
                              ].filter(Boolean),
                            ),
                          ]
                        : current.filter((id) => id !== permission.id),
                    )
                  }
                  className="mt-0.5 size-4 accent-blue-700"
                />
                <span className="text-sm text-slate-700">
                  {permission.label}
                  {selected.some(
                    (id) => requiredPermissions[id] === permission.id,
                  ) && (
                    <span className="mt-1 block text-xs font-normal text-slate-400">
                      Necessária para outra atividade selecionada
                    </span>
                  )}
                </span>
              </label>
            ))}
          </div>
        </fieldset>
        {role && (
          <p className="text-xs leading-5 text-amber-800">
            As alterações valem para todos os usuários deste cargo.
          </p>
        )}
        {error && (
          <div
            role="alert"
            className="rounded-lg bg-rose-50 p-3 text-sm text-rose-700"
          >
            {error}
          </div>
        )}
        <FormActions busy={busy} onClose={onClose} label="Salvar cargo" />
      </form>
    </Dialog>
  );
}

function Dialog({
  title,
  children,
  busy,
  onClose,
}: {
  title: string;
  children: ReactNode;
  busy: boolean;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDivElement>(null);
  const closeRef = useRef(onClose);
  const busyRef = useRef(busy);
  closeRef.current = onClose;
  busyRef.current = busy;
  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    (
      dialog.current?.querySelector<HTMLElement>("input, select") ||
      dialog.current?.querySelector<HTMLElement>("button")
    )?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !busyRef.current) closeRef.current();
      if (event.key !== "Tab") return;
      const fields = [
        ...(dialog.current?.querySelectorAll<HTMLElement>(
          "input:not(:disabled),select:not(:disabled),button:not(:disabled),a[href]",
        ) || []),
      ];
      const first = fields[0],
        last = fields[fields.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last?.focus();
      }
      if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first?.focus();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = previousOverflow;
      document.removeEventListener("keydown", onKey);
      previous?.focus();
    };
  }, []);
  return (
    <div
      className="fixed inset-0 z-[80] flex items-center justify-center bg-slate-950/40 p-4"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget && !busy) onClose();
      }}
    >
      <div
        ref={dialog}
        role="dialog"
        aria-modal="true"
        aria-labelledby="access-dialog-title"
        className="max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-2xl bg-white p-6 shadow-xl"
      >
        <div className="mb-5 flex items-center justify-between gap-3">
          <h3
            id="access-dialog-title"
            className="text-lg font-semibold text-slate-900"
          >
            {title}
          </h3>
          <button
            type="button"
            onClick={onClose}
            disabled={busy}
            aria-label="Fechar"
            className="rounded-lg p-2 text-slate-400 hover:bg-slate-100"
          >
            <X size={19} />
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-sm font-medium text-slate-700">
        {label}
      </span>
      <div className="field-control">{children}</div>
    </label>
  );
}

function FormActions({
  busy,
  onClose,
  label,
}: {
  busy: boolean;
  onClose: () => void;
  label: string;
}) {
  return (
    <div className="flex justify-end gap-3 border-t border-slate-100 pt-5">
      <button
        type="button"
        onClick={onClose}
        disabled={busy}
        className="rounded-lg border border-slate-200 px-4 py-2.5 text-sm text-slate-600 disabled:opacity-50"
      >
        Cancelar
      </button>
      <button
        disabled={busy}
        className="inline-flex items-center gap-2 rounded-lg bg-blue-700 px-4 py-2.5 text-sm font-medium text-white hover:bg-blue-800 disabled:opacity-50"
      >
        {busy ? (
          <LoaderCircle size={16} className="animate-spin" />
        ) : (
          <UserCheck size={16} />
        )}
        {busy ? "Salvando…" : label}
      </button>
    </div>
  );
}

function PageControls({
  page,
  pages,
  total,
  busy,
  onChange,
}: {
  page: number;
  pages: number;
  total: number;
  busy: boolean;
  onChange: (page: number) => void;
}) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 px-5 py-3 text-xs text-slate-500">
      <span>
        {total} {total === 1 ? "registro" : "registros"} · Página {page} de{" "}
        {Math.max(1, pages)}
      </span>
      <div className="flex gap-2">
        <button
          disabled={busy || page <= 1}
          onClick={() => onChange(page - 1)}
          className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-3 py-2 text-slate-600 disabled:opacity-40"
        >
          <ChevronLeft size={15} />
          Anterior
        </button>
        <button
          disabled={busy || page >= pages}
          onClick={() => onChange(page + 1)}
          className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-3 py-2 text-slate-600 disabled:opacity-40"
        >
          Próxima
          <ChevronRight size={15} />
        </button>
      </div>
    </div>
  );
}

function dateLabel(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? "Data não informada"
    : date.toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });
}

function auditLabel(value: string) {
  const labels: Record<string, string> = {
    "user.created": "Usuário adicionado",
    "user.updated": "Dados do usuário atualizados",
    "user.disabled": "Acesso suspenso",
    "user.enabled": "Acesso reativado",
    "role.created": "Cargo criado",
    "role.updated": "Cargo atualizado",
    "auth.login": "Entrada no sistema",
    "auth.logout": "Saída do sistema",
    "auth.setup": "Conta de proprietário criada",
  };
  return (
    labels[value] || (/^[a-z_.]+$/.test(value) ? "Alteração de acesso" : value)
  );
}
