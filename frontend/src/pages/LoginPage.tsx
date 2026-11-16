import { useState } from "react";
import { ArrowRight, LoaderCircle, LockKeyhole } from "lucide-react";
import { authApi, publicMessage } from "../api/auth";
import { Brand, GoogleMark } from "../components/Brand";
import type { AuthSession } from "../types/auth";

const authErrors = new Map([
  ["cancelled", "A entrada com Google foi cancelada."],
  ["access_denied", "Esta conta não tem acesso ao Trajetto."],
  ["expired", "A tentativa de acesso expirou. Entre com o Google novamente."],
  [
    "provider",
    "Não foi possível entrar com o Google. Tente novamente em instantes.",
  ],
]);

export function LoginPage({
  session,
  sessionExpired,
}: {
  session: AuthSession;
  sessionExpired: boolean;
}) {
  const [busy, setBusy] = useState(false);
  const authCode = new URLSearchParams(window.location.search).get("auth_error") || "";
  const [error, setError] = useState(() => authErrors.get(authCode) || "");
  const ready = session.google_enabled && session.owner_configured;
  const signInLabel =
    authCode === "access_denied"
      ? "Usar outra conta Google"
      : "Continuar com o Google";

  async function signIn() {
    setBusy(true);
    setError("");
    try {
      const { authorization_url } = await authApi.google();
      const target = new URL(authorization_url);
      if (target.origin !== "https://accounts.google.com")
        throw new Error("Não foi possível iniciar o acesso.");
      window.location.assign(target.href);
    } catch (failure) {
      setError(publicMessage(failure instanceof Error ? failure.message : ""));
      setBusy(false);
    }
  }

  return (
    <main className="login-layout">
      <section className="login-access">
        <div className="login-brand">
          <Brand />
        </div>
        <div className="login-form-area">
          <h1>Entrar no Trajetto</h1>
          <p className="login-intro">Use sua conta Google institucional.</p>
          {sessionExpired && (
            <div className="login-notice" role="status">
              Sua sessão terminou. Entre novamente para continuar.
            </div>
          )}
          {error && (
            <div className="login-error" role="alert">
              {error}
            </div>
          )}
          <button
            className="google-button"
            onClick={() => void signIn()}
            disabled={busy || !ready}
          >
            {busy ? (
              <LoaderCircle size={20} className="animate-spin" />
            ) : (
              <GoogleMark />
            )}
            <span>
              {busy ? "Conectando ao Google…" : signInLabel}
            </span>
            <ArrowRight size={18} className="ml-auto text-slate-400" />
          </button>
          {!ready && (
            <div className="login-notice" role="status">
              O acesso com Google está indisponível no momento.
            </div>
          )}
          <div className="login-divider" />
          <div className="login-privacy">
            <LockKeyhole size={16} />
            <p>Acesso restrito à equipe autorizada.</p>
          </div>
        </div>
        <footer className="login-access-footer">
          CEST · Acompanhamento de egressos
        </footer>
      </section>
    </main>
  );
}
