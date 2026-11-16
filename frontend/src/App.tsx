import { useCallback, useEffect, useRef, useState } from "react";
import { LoaderCircle } from "lucide-react";
import { authApi, publicMessage } from "./api/auth";
import { AppShell } from "./components/AppShell";
import { AnalysisPage } from "./pages/AnalysisPage";
import { BaseEgressosPage } from "./pages/BaseEgressosPage";
import { ReportsPage } from "./pages/ReportsPage";
import { LoginPage } from "./pages/LoginPage";
import { AccountPage } from "./pages/AccountPage";
import { AccessPage } from "./pages/AccessPage";
import type { AuthSession, AuthUser } from "./types/auth";
import type { AppPage, StudentRecord } from "./types/trajetto";

function pageFromHash(): AppPage {
  const value = window.location.hash.replace(/^#\/?/, "").split("?")[0];
  return ["analise", "base", "relatorios", "acessos", "conta"].includes(value)
    ? (value as AppPage)
    : "relatorios";
}

function setHash(page: AppPage) {
  if (window.location.hash !== `#/${page}`) window.location.hash = `#/${page}`;
}

function allowed(user: AuthUser, page: AppPage) {
  if (page === "conta") return true;
  if (page === "acessos") return user.is_owner;
  const permission = {
    analise: "analysis.run",
    base: "students.read",
    relatorios: "reports.read",
  }[page];
  return user.is_owner || user.permissions.includes(permission);
}

function firstPage(user: AuthUser): AppPage {
  return (
    (["relatorios", "base", "analise", "conta"] as AppPage[]).find((page) =>
      allowed(user, page),
    ) || "conta"
  );
}

export default function App() {
  const [session, setSession] = useState<AuthSession | null>(null);
  const [booting, setBooting] = useState(true);
  const [bootError, setBootError] = useState("");
  const [sessionExpired, setSessionExpired] = useState(false);
  const [page, setPage] = useState<AppPage>(pageFromHash);
  const [collapsed, setCollapsed] = useState(
    () => localStorage.getItem("trajetto:sidebar-collapsed") === "1",
  );
  const [mobileOpen, setMobileOpen] = useState(false);
  const [baseQuery, setBaseQuery] = useState("");
  const [analysisStudent, setAnalysisStudent] = useState<StudentRecord | null>(
    null,
  );
  const sessionRevision = useRef(0);

  const acceptSession = useCallback((data: AuthSession) => {
    sessionRevision.current += 1;
    setSession(data);
    setBootError("");
    setBooting(false);
    if (data.user) setSessionExpired(false);
  }, []);

  const refreshSession = useCallback(async () => {
    const revision = ++sessionRevision.current;
    try {
      const data = await authApi.session();
      if (revision !== sessionRevision.current) return null;
      acceptSession(data);
      return data;
    } catch (error) {
      if (revision === sessionRevision.current) {
        setBootError(
          publicMessage(error instanceof Error ? error.message : ""),
        );
        setBooting(false);
      }
      return null;
    }
  }, [acceptSession]);

  useEffect(() => {
    void refreshSession();
  }, [refreshSession]);

  useEffect(() => {
    const expired = () => {
      sessionRevision.current += 1;
      setSession((current) => (current ? { ...current, user: null } : current));
      setSessionExpired(true);
      setAnalysisStudent(null);
    };
    const refresh = () => {
      void refreshSession();
    };
    const visibility = () => {
      if (document.visibilityState === "visible") refresh();
    };
    window.addEventListener("trajetto:unauthorized", expired);
    window.addEventListener("trajetto:session-refresh", refresh);
    window.addEventListener("focus", refresh);
    document.addEventListener("visibilitychange", visibility);
    return () => {
      window.removeEventListener("trajetto:unauthorized", expired);
      window.removeEventListener("trajetto:session-refresh", refresh);
      window.removeEventListener("focus", refresh);
      document.removeEventListener("visibilitychange", visibility);
    };
  }, [refreshSession]);

  useEffect(() => {
    const handleHash = () => setPage(pageFromHash());
    window.addEventListener("hashchange", handleHash);
    return () => window.removeEventListener("hashchange", handleHash);
  }, []);

  useEffect(() => {
    const user = session?.user;
    if (!user) return;
    const next = allowed(user, page) ? page : firstPage(user);
    if (next !== page) setPage(next);
    setHash(next);
  }, [session, page]);

  useEffect(() => {
    localStorage.setItem("trajetto:sidebar-collapsed", collapsed ? "1" : "0");
  }, [collapsed]);

  async function navigate(next: AppPage) {
    const current = await refreshSession();
    if (!current?.user || !allowed(current.user, next)) return;
    if (next === "analise") setAnalysisStudent(null);
    setPage(next);
    setHash(next);
    setMobileOpen(false);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  async function redo(student: StudentRecord) {
    const current = await refreshSession();
    if (!current?.user || !allowed(current.user, "analise")) return;
    setAnalysisStudent(student);
    setPage("analise");
    setHash("analise");
    setMobileOpen(false);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  async function search(query: string) {
    setBaseQuery(query);
    await navigate("base");
  }

  async function logout() {
    sessionRevision.current += 1;
    try {
      const data = await authApi.logout();
      acceptSession(data);
      setSessionExpired(false);
      setAnalysisStudent(null);
      setMobileOpen(false);
    } catch (error) {
      setBootError(publicMessage(error instanceof Error ? error.message : ""));
    }
  }

  if (booting)
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50">
        <div role="status" className="text-center text-sm text-slate-500">
          <LoaderCircle
            size={26}
            className="mx-auto mb-3 animate-spin text-blue-700"
          />
          Preparando seu acesso…
        </div>
      </div>
    );
  if (!session)
    return (
      <div className="flex min-h-screen items-center justify-center p-6">
        <div className="card max-w-md p-8 text-center">
          <h1 className="mb-3 text-xl font-semibold text-slate-900">
            Não foi possível abrir o Trajetto
          </h1>
          <p className="text-sm leading-6 text-slate-500">
            {bootError || "Verifique sua conexão e tente novamente."}
          </p>
          <button
            onClick={() => {
              setBooting(true);
              void refreshSession();
            }}
            className="mt-5 rounded-lg bg-blue-700 px-5 py-3 text-sm text-white"
          >
            Tentar novamente
          </button>
        </div>
      </div>
    );
  if (!session.user)
    return <LoginPage session={session} sessionExpired={sessionExpired} />;

  const user = session.user;
  const can = (permission: string) =>
    user.is_owner || user.permissions.includes(permission);
  const visiblePage = allowed(user, page) ? page : firstPage(user);
  const accessKey = `${user.id}:${[...user.permissions].sort().join(",")}`;

  return (
    <AppShell
      page={visiblePage}
      collapsed={collapsed}
      mobileOpen={mobileOpen}
      user={user}
      can={can}
      onToggleSidebar={() => setCollapsed((value) => !value)}
      onOpenMobileMenu={() => setMobileOpen(true)}
      onCloseMobileMenu={() => setMobileOpen(false)}
      onNavigate={(next) => void navigate(next)}
      onNewAnalysis={() => void navigate("analise")}
      onSearch={(query) => void search(query)}
      onLogout={() => void logout()}
    >
      {bootError && (
        <div
          role="alert"
          className="mb-5 rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800"
        >
          {bootError}
        </div>
      )}
      <div key={accessKey} className="animate-page-in">
        {visiblePage === "analise" && can("analysis.run") && (
          <AnalysisPage
            student={analysisStudent}
            onStudentUpdated={setAnalysisStudent}
            can={can}
          />
        )}
        {visiblePage === "base" && can("students.read") && (
          <BaseEgressosPage
            initialQuery={baseQuery}
            onRedo={(record) => void redo(record)}
            can={can}
          />
        )}
        {visiblePage === "relatorios" && can("reports.read") && (
          <ReportsPage can={can} />
        )}
        {visiblePage === "acessos" && user.is_owner && (
          <AccessPage user={user} />
        )}
        {visiblePage === "conta" && (
          <AccountPage user={user} onLogout={() => void logout()} />
        )}
      </div>
    </AppShell>
  );
}
