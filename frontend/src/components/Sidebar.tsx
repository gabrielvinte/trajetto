import { useEffect, useRef } from "react";
import { Brand } from "./Brand";
import type { CSSProperties } from "react";
import {
  BarChart3,
  LogOut,
  Menu,
  PanelLeftClose,
  ScanSearch,
  Settings2,
  ShieldCheck,
  Table2,
  X,
} from "lucide-react";
import type { AppPage } from "../types/trajetto";
import type { AuthUser } from "../types/auth";
import { cx } from "../lib/utils";

const items: Array<{
  id: AppPage;
  label: string;
  icon: typeof ScanSearch;
  permission: string;
}> = [
  {
    id: "relatorios",
    label: "Visão geral",
    icon: BarChart3,
    permission: "reports.read",
  },
  {
    id: "base",
    label: "Base de egressos",
    icon: Table2,
    permission: "students.read",
  },
  {
    id: "analise",
    label: "Nova análise",
    icon: ScanSearch,
    permission: "analysis.run",
  },
];

interface SidebarProps {
  page: AppPage;
  collapsed: boolean;
  mobileOpen: boolean;
  user: AuthUser;
  can: (permission: string) => boolean;
  onLogout: () => void;
  onNavigate: (page: AppPage) => void;
  onToggle: () => void;
  onCloseMobile: () => void;
}

export function Sidebar({
  page,
  collapsed,
  mobileOpen,
  user,
  can,
  onLogout,
  onNavigate,
  onToggle,
  onCloseMobile,
}: SidebarProps) {
  const rail = useRef<HTMLElement>(null);
  useEffect(() => {
    if (!mobileOpen) return;
    const previous = document.body.style.overflow;
    const previousFocus = document.activeElement as HTMLElement | null;
    document.body.style.overflow = "hidden";
    rail.current
      ?.querySelector<HTMLButtonElement>("[data-close-mobile]")
      ?.focus();
    const escape = (event: KeyboardEvent) => {
      if (event.key === "Escape") onCloseMobile();
      if (event.key === "Tab") {
        const buttons = Array.from(
          rail.current?.querySelectorAll<HTMLButtonElement>(
            "button:not([disabled])",
          ) || [],
        ).filter((button) => button.getClientRects().length);
        const first = buttons[0];
        const last = buttons[buttons.length - 1];
        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault();
          last?.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault();
          first?.focus();
        }
      }
    };
    window.addEventListener("keydown", escape);
    return () => {
      document.body.style.overflow = previous;
      window.removeEventListener("keydown", escape);
      previousFocus?.focus();
    };
  }, [mobileOpen, onCloseMobile]);
  const railCollapsed = collapsed && !mobileOpen;
  const navigation = [
    ...items.filter((item) => can(item.permission)),
    ...(user.is_owner
      ? [
          {
            id: "acessos" as AppPage,
            label: "Usuários e cargos",
            icon: ShieldCheck,
            permission: "",
          },
        ]
      : []),
  ];
  return (
    <>
      {mobileOpen && (
        <button
          aria-label="Fechar menu"
          className="fixed inset-0 z-40 bg-slate-950/35 lg:hidden"
          onClick={onCloseMobile}
        />
      )}

      <aside
        ref={rail}
        role={mobileOpen ? "dialog" : undefined}
        aria-modal={mobileOpen || undefined}
        aria-label="Menu principal"
        className={cx(
          "sidebar-rail fixed inset-y-0 left-0 z-50 flex flex-col overflow-hidden border-r border-slate-800 bg-slate-900 text-white",
          "max-lg:-translate-x-full",
          mobileOpen && "sidebar-mobile-open max-lg:translate-x-0",
        )}
        style={
          {
            "--sidebar-desktop-width": `${railCollapsed ? 80 : 256}px`,
          } as CSSProperties
        }
      >
        <div className="sidebar-brand flex h-[92px] shrink-0 items-center px-5">
          <div className={cx("min-w-0 flex-1", railCollapsed && "hidden")}>
            <Brand light />
          </div>

          <button
            type="button"
            onClick={onToggle}
            className={cx(
              "grid size-9 shrink-0 place-items-center rounded-lg border border-slate-700 text-slate-300 transition-colors hover:bg-white/10 hover:text-white max-lg:hidden",
              railCollapsed && "mx-auto",
            )}
            title={railCollapsed ? "Expandir menu" : "Recolher menu"}
            aria-label={railCollapsed ? "Expandir menu" : "Recolher menu"}
            aria-expanded={!railCollapsed}
          >
            {railCollapsed ? <Menu size={18} /> : <PanelLeftClose size={18} />}
          </button>

          <button
            type="button"
            onClick={onCloseMobile}
            data-close-mobile
            className="ml-auto grid size-9 place-items-center rounded-lg border border-slate-700 text-slate-300 lg:hidden"
            aria-label="Fechar menu"
          >
            <X size={18} />
          </button>
        </div>

        <nav
          className="sidebar-navigation flex-1 p-3 pt-5"
          aria-label="Navegação principal"
        >
          {!railCollapsed && (
            <div className="px-3 pb-2 text-[10px] font-semibold uppercase tracking-[0.12em] text-slate-500">
              NAVEGAÇÃO
            </div>
          )}
          <div className="space-y-1.5">
            {navigation.map((item) => {
              const Icon = item.icon;
              const active = item.id === page;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => {
                    onNavigate(item.id);
                    onCloseMobile();
                  }}
                  className={cx(
                    "sidebar-item flex h-12 w-full items-center gap-3 rounded-xl px-3 text-sm font-medium transition-colors",
                    active
                      ? "sidebar-item-active"
                      : "text-slate-300 hover:bg-white/10 hover:text-white",
                    railCollapsed && "justify-center px-0",
                  )}
                  title={railCollapsed ? item.label : undefined}
                  aria-label={railCollapsed ? item.label : undefined}
                  aria-current={active ? "page" : undefined}
                >
                  <Icon size={18} strokeWidth={2} />
                  {!railCollapsed && (
                    <span className="whitespace-nowrap">{item.label}</span>
                  )}
                </button>
              );
            })}
          </div>
        </nav>
        <div className="shrink-0 border-t border-slate-800 p-3">
          <button
            type="button"
            onClick={() => onNavigate("conta")}
            title={railCollapsed ? "Minha conta" : undefined}
            aria-label={railCollapsed ? "Minha conta" : undefined}
            className={cx(
              "flex w-full items-center gap-3 rounded-lg p-2.5 text-left transition-colors hover:bg-white/10",
              railCollapsed && "justify-center px-0",
            )}
          >
            <span className="grid size-8 shrink-0 place-items-center rounded-full bg-white/15 text-xs font-semibold text-slate-100">
              {user.name.trim().slice(0, 1).toUpperCase()}
            </span>
            {!railCollapsed && (
              <span className="min-w-0 flex-1">
                <span className="block truncate text-sm font-medium text-white">
                  {user.name}
                </span>
                <span className="mt-0.5 block truncate text-[11px] text-slate-400">
                  {user.role_name}
                </span>
              </span>
            )}
            {!railCollapsed && (
              <Settings2 size={16} className="shrink-0 text-slate-500" />
            )}
          </button>
          <button
            type="button"
            onClick={onLogout}
            title={railCollapsed ? "Sair da conta" : undefined}
            aria-label={railCollapsed ? "Sair da conta" : undefined}
            className={cx(
              "mt-1 flex h-10 w-full items-center gap-3 rounded-lg px-3 text-sm text-slate-400 transition-colors hover:bg-white/10 hover:text-white",
              railCollapsed && "justify-center px-0",
            )}
          >
            <LogOut size={17} />
            {!railCollapsed && "Sair da conta"}
          </button>
        </div>
      </aside>
    </>
  );
}
