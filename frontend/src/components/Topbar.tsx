import { Menu, Plus, Search } from "lucide-react";
import { useState } from "react";
import type { AppPage } from "../types/trajetto";

const titles: Record<AppPage, string> = {
  analise: "Análise de egresso",
  base: "Base de egressos",
  relatorios: "Visão geral",
  acessos: "Usuários e cargos",
  conta: "Minha conta",
};

interface TopbarProps {
  page: AppPage;
  onNewAnalysis: () => void;
  onSearch: (query: string) => void;
  onOpenMobileMenu: () => void;
  can: (permission: string) => boolean;
}

export function Topbar({
  page,
  onNewAnalysis,
  onSearch,
  onOpenMobileMenu,
  can,
}: TopbarProps) {
  const [query, setQuery] = useState("");

  return (
    <header className="workspace-topbar sticky top-0 z-30 flex min-h-[76px] items-center justify-between gap-3 border-b border-slate-200 px-4 backdrop-blur-sm sm:px-6 lg:px-8 xl:px-10">
      <div className="flex min-w-0 items-center gap-3">
        <button
          type="button"
          onClick={onOpenMobileMenu}
          className="grid size-9 shrink-0 place-items-center rounded-lg border border-slate-200 bg-white text-slate-600 lg:hidden"
          aria-label="Abrir menu"
        >
          <Menu size={18} />
        </button>
        <div className="flex min-w-0 items-center gap-3 text-sm">
          <span className="hidden text-slate-400 xl:inline">Trajetto</span>
          <span className="hidden text-slate-300 xl:inline">/</span>
          <h1 className="truncate font-medium text-slate-700">
            {titles[page]}
          </h1>
        </div>
      </div>

      <div className="flex items-center gap-2 sm:gap-3">
        {can("students.read") && (
          <form
            className="relative hidden w-[min(320px,34vw)] md:block"
            onSubmit={(event) => {
              event.preventDefault();
              onSearch(query.trim());
            }}
          >
            <Search
              className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400"
              size={16}
            />
            <input
              aria-label="Buscar egresso"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Buscar egresso"
              className="h-10 w-full rounded-full border border-slate-200 bg-white pl-10 pr-4 text-sm outline-none transition focus:border-blue-400 focus:ring-2 focus:ring-blue-100"
            />
          </form>
        )}

        {can("analysis.run") && (
          <button
            type="button"
            onClick={onNewAnalysis}
            className="inline-flex h-10 items-center gap-2 rounded-lg bg-blue-700 px-3.5 text-sm font-medium text-white transition-colors hover:bg-blue-800 sm:px-4"
          >
            <Plus size={17} />
            <span className="hidden sm:inline">Nova análise</span>
            <span className="sr-only sm:hidden">Nova análise</span>
          </button>
        )}
      </div>
    </header>
  );
}
