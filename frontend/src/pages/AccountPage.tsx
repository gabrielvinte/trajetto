import { CheckCircle2, LogOut, ShieldCheck } from "lucide-react";
import { GoogleMark } from "../components/Brand";
import type { AuthUser } from "../types/auth";

export function AccountPage({
  user,
  onLogout,
}: {
  user: AuthUser;
  onLogout: () => void;
}) {
  return (
    <div className="mx-auto max-w-3xl">
      <h2 className="page-title">Minha conta</h2>
      <section className="card mt-8 overflow-hidden">
        <div className="account-banner" />
        <div className="px-6 pb-7 sm:px-8">
          <div className="account-avatar">
            {user.name.slice(0, 1).toUpperCase()}
          </div>
          <div className="mt-4 flex flex-wrap items-start justify-between gap-4">
            <div>
              <h3 className="text-xl font-semibold">{user.name}</h3>
              <p className="mt-1 break-all text-sm text-slate-500">
                {user.email}
              </p>
            </div>
            <span className="inline-flex items-center gap-2 rounded-full bg-blue-50 px-3 py-1.5 text-xs font-medium text-blue-700">
              <ShieldCheck size={14} />
              {user.role_name}
            </span>
          </div>
          <div className="mt-7 flex items-start gap-4 rounded-xl border border-slate-200 p-5">
            <GoogleMark />
            <div>
              <h4 className="text-sm font-semibold">Conta Google vinculada</h4>
              <p className="mt-1 text-sm leading-6 text-slate-500">
                Senha, recuperação de conta e verificação em duas etapas são
                gerenciadas na sua conta Google.
              </p>
              <a
                href="https://myaccount.google.com/security"
                target="_blank"
                rel="noopener noreferrer"
                className="mt-3 inline-flex text-sm font-medium text-blue-700 hover:underline"
              >
                Gerenciar segurança no Google ↗
              </a>
            </div>
            <CheckCircle2
              className="ml-auto shrink-0 text-emerald-600"
              size={18}
            />
          </div>
        </div>
        <div className="flex items-center justify-between gap-4 border-t border-slate-200 bg-slate-50/60 px-6 py-5 sm:px-8">
          <span className="text-xs text-slate-500">
            Encerre seu acesso ao usar um computador compartilhado.
          </span>
          <button
            onClick={onLogout}
            className="inline-flex shrink-0 items-center gap-2 text-sm font-medium text-slate-700 hover:text-blue-700"
          >
            <LogOut size={16} />
            Sair da conta
          </button>
        </div>
      </section>
    </div>
  );
}
