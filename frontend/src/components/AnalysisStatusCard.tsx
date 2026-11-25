import { Check, CircleAlert, LoaderCircle } from "lucide-react";
import type { AnalysisStatus } from "../types/trajetto";
import { Card } from "./Card";

interface AnalysisStatusCardProps {
  status: AnalysisStatus | null;
  trackingError: boolean;
  onRetryTracking: () => void;
  onSave: () => void;
  onExportPdf: () => void;
  saving: boolean;
  exporting: boolean;
  canSave: boolean;
  canExport: boolean;
}

export function AnalysisStatusCard({
  status,
  trackingError,
  onRetryTracking,
  onSave,
  onExportPdf,
  saving,
  exporting,
  canSave,
  canExport,
}: AnalysisStatusCardProps) {
  if (!status) return null;

  const running = status.running && !trackingError;
  const completed = Boolean(status.extracted_content && !status.running && !status.error);
  const sources = Object.entries(status.source_discovery || {})
    .filter(([, value]) => value?.encontrado)
    .map(([name]) => name);
  const sourceNotices = Object.entries(status.source_discovery || {}).flatMap(
    ([name, source]) => {
      const message = source?.erro || source?.aviso;
      return typeof message === "string" && message.trim()
        ? [{ name, message }]
        : [];
    },
  );
  const failureTitle =
    status.status === "start_failed" ? "Análise não iniciada" : "Análise interrompida";
  const title = trackingError
    ? "Acompanhamento interrompido"
    : status.error
      ? failureTitle
      : completed
        ? "Análise concluída"
        : "Análise em andamento";

  return (
    <Card className="p-5 sm:p-6 xl:sticky xl:top-[92px]">
      <div role={status.error || trackingError ? "alert" : "status"}>
        <h3 className="flex items-center gap-2 font-semibold text-slate-900">
          {running && (
            <LoaderCircle aria-hidden="true" size={18} className="animate-spin text-[var(--cest-blue)]" />
          )}
          {completed && <Check aria-hidden="true" size={18} className="text-[var(--cest-blue)]" />}
          {(status.error || trackingError) && (
            <CircleAlert aria-hidden="true" size={18} className="shrink-0 text-rose-700" />
          )}
          {title}
        </h3>

        {status.student_data?.name && (
          <p className="mt-2 break-words text-sm text-slate-700">{status.student_data.name}</p>
        )}
        {running && status.progress && (
          <p className="mt-2 text-sm text-slate-600">{status.progress}</p>
        )}
        {status.error && (
          <p className="mt-3 text-sm leading-6 text-rose-800">{status.error}</p>
        )}
        {trackingError && (
          <p className="mt-3 text-sm leading-6 text-slate-600">
            A análise pode continuar no servidor. Consulte o andamento novamente.
          </p>
        )}
      </div>

      {trackingError && (
        <button
          type="button"
          onClick={onRetryTracking}
          className="mt-3 text-sm font-medium text-[var(--cest-blue)] hover:underline"
        >
          Consultar andamento
        </button>
      )}

      {sources.length > 0 && (
        <dl className="mt-4 border-t border-slate-200 pt-3 text-sm">
          <dt className="font-medium text-slate-700">Fontes consultadas</dt>
          <dd className="mt-1 break-words text-slate-600">{sources.join(", ")}</dd>
        </dl>
      )}
      {sourceNotices.length > 0 && (
        <ul className="mt-3 space-y-1 text-sm text-slate-600">
          {sourceNotices.map(({ name, message }) => (
            <li key={name} className="break-words">{message}</li>
          ))}
        </ul>
      )}

      {completed && (canSave || canExport) && (
        <div className="mt-5 flex flex-wrap gap-2">
          {canSave && (
            <button
              type="button"
              onClick={onSave}
              disabled={saving || exporting}
              className="min-h-10 rounded-lg bg-[var(--cest-blue)] px-4 text-sm font-medium text-white hover:bg-[var(--cest-blue-hover)] disabled:opacity-60"
            >
              {saving ? "Salvando…" : "Salvar resultado"}
            </button>
          )}
          {canExport && (
            <button
              type="button"
              onClick={onExportPdf}
              disabled={saving || exporting}
              className="min-h-10 rounded-lg border border-slate-200 bg-white px-4 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-60"
            >
              {exporting ? "Gerando PDF…" : "Exportar PDF"}
            </button>
          )}
        </div>
      )}
    </Card>
  );
}
