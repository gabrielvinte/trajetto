import type { CSSProperties, PropsWithChildren } from "react";
import type { AppPage } from "../types/trajetto";
import type { AuthUser } from "../types/auth";
import { Sidebar } from "./Sidebar";
import { Topbar } from "./Topbar";

interface AppShellProps extends PropsWithChildren {
  page: AppPage;
  collapsed: boolean;
  mobileOpen: boolean;
  user: AuthUser;
  can: (permission: string) => boolean;
  onToggleSidebar: () => void;
  onOpenMobileMenu: () => void;
  onCloseMobileMenu: () => void;
  onNavigate: (page: AppPage) => void;
  onNewAnalysis: () => void;
  onSearch: (query: string) => void;
  onLogout: () => void;
}

export function AppShell({
  page,
  collapsed,
  mobileOpen,
  user,
  can,
  onToggleSidebar,
  onOpenMobileMenu,
  onCloseMobileMenu,
  onNavigate,
  onNewAnalysis,
  onSearch,
  onLogout,
  children,
}: AppShellProps) {
  return (
    <div className="workspace min-h-screen text-slate-900">
      <a
        href="#main-content"
        className="skip-link"
        onClick={(event) => {
          event.preventDefault();
          document.getElementById("main-content")?.focus();
        }}
      >
        Ir para o conteúdo
      </a>
      <Sidebar
        page={page}
        collapsed={collapsed}
        mobileOpen={mobileOpen}
        user={user}
        can={can}
        onLogout={onLogout}
        onNavigate={onNavigate}
        onToggle={onToggleSidebar}
        onCloseMobile={onCloseMobileMenu}
      />

      <div
        className="app-main min-h-screen transition-[margin] duration-200"
        inert={mobileOpen}
        style={
          { "--sidebar-width": `${collapsed ? 80 : 256}px` } as CSSProperties
        }
      >
        <Topbar
          page={page}
          onNewAnalysis={onNewAnalysis}
          onSearch={onSearch}
          onOpenMobileMenu={onOpenMobileMenu}
          can={can}
        />
        <main
          id="main-content"
          tabIndex={-1}
          className="workspace-content w-full px-4 py-6 sm:px-6 lg:px-8 xl:px-10 xl:py-9"
        >
          <div className="mx-auto max-w-[1600px]">{children}</div>
        </main>
        <footer className="workspace-footer">
          <span>Trajetto</span>
          <span>CEST · Acompanhamento de egressos</span>
        </footer>
      </div>
    </div>
  );
}
