import { useEffect, useId, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { FileDown, LoaderCircle, RotateCw, Trash2, X } from "lucide-react";
import { trajettoApi } from "../api/trajetto";
import { downloadBlob, formatDate, sanitizeFilename } from "../lib/utils";
import type { StudentRecord } from "../types/trajetto";
import { AnalysisReport } from "./AnalysisReport";

interface StudentDrawerProps {
  student: StudentRecord | null;
  loading?: boolean;
  error?: string;
  can: (permission: string) => boolean;
  onClose: () => void;
  onRetry: () => void;
  onRedo: (student: StudentRecord) => void;
  onDeleted: (id: string | number) => void;
}

export function StudentDrawer({
  student,
  loading = false,
  error = "",
  can,
  onClose,
  onRetry,
  onRedo,
  onDeleted,
}: StudentDrawerProps) {
  const titleId = useId();
  const panel = useRef<HTMLElement>(null);
  const close = useRef<HTMLButtonElement>(null);
  const closeAction = useRef(onClose);
  const [exporting, setExporting] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [actionError, setActionError] = useState("");
  closeAction.current = onClose;
  const open = Boolean(student);

  useEffect(() => {
    if (!open) return;
    const previous = document.activeElement as HTMLElement | null;
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    close.current?.focus();
    const handleKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") closeAction.current();
      if (event.key !== "Tab") return;
      const controls = panel.current?.querySelectorAll<HTMLElement>(
        'button:not(:disabled), a[href], input, select, [tabindex="0"]',
      );
      if (!controls?.length) return;
      const first = controls[0];
      const last = controls[controls.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };
    document.addEventListener("keydown", handleKey);
    return () => {
      document.body.style.overflow = overflow;
      document.removeEventListener("keydown", handleKey);
      previous?.focus();
    };
  }, [open]);
  useEffect(() => setActionError(""), [student?.id]);

  async function exportPdf() {
    if (student?.id === undefined) return;
    setExporting(true);
    setActionError("");
    try {
      downloadBlob(
        await trajettoApi.studentPdf(student.id),
        `trajetto_${sanitizeFilename(student.student_name)}.pdf`,
      );
    } catch (reason) {
      setActionError(
        reason instanceof Error
          ? reason.message
          : "Não foi possível preparar o documento.",
      );
    } finally {
      setExporting(false);
    }
  }

  async function deleteStudent() {
    if (
      student?.id === undefined ||
      !window.confirm(
        `Excluir o registro de ${student.student_name || "este egresso"}? Esta ação não poderá ser desfeita.`,
      )
    )
      return;
    const id = student.id;
    setDeleting(true);
    setActionError("");
    try {
      await trajettoApi.removeStudent(id);
      onDeleted(id);
    } catch (reason) {
      setActionError(
        reason instanceof Error
          ? reason.message
          : "Não foi possível excluir o registro.",
      );
    } finally {
      setDeleting(false);
    }
  }

  if (!student) return null;
  return createPortal(
    <div className="fixed inset-0 z-[80]">
      <div
        className="absolute inset-0 bg-slate-950/35"
        onClick={onClose}
        aria-hidden="true"
      />
      <aside
        ref={panel}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className="absolute inset-y-0 right-0 w-full max-w-[980px] overflow-y-auto border-l border-slate-200 bg-slate-50 shadow-xl animate-card-in"
      >
        <div className="sticky top-0 z-20 border-b border-slate-200 bg-white px-4 py-4 sm:px-6">
          <div className="flex items-center gap-4">
            <div className="min-w-0 flex-1">
              <div className="text-xs text-slate-500">
                Trajetória do egresso
              </div>
              <h2
                id={titleId}
                className="mt-1 truncate text-lg font-semibold text-slate-900"
              >
                {student.student_name || "Egresso"}
              </h2>
              <p className="mt-1 truncate text-xs text-slate-500">
                {student.course || "Curso não informado"}
                {student.graduation_year
                  ? ` · Formação em ${student.graduation_year}`
                  : ""}
              </p>
            </div>
            <button
              ref={close}
              type="button"
              onClick={onClose}
              className="action-icon shrink-0"
              aria-label="Fechar detalhes"
            >
              <X size={18} />
            </button>
          </div>
          {!loading && !error && (
            <div className="mt-4 flex flex-wrap gap-2">
              {can("reports.export") &&
                can("students.read") &&
                student.id !== undefined && (
                  <button
                    type="button"
                    disabled={exporting || deleting}
                    onClick={exportPdf}
                    className="inline-flex h-9 items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                  >
                    {exporting ? (
                      <LoaderCircle size={15} className="animate-spin" />
                    ) : (
                      <FileDown size={15} />
                    )}{" "}
                    Baixar relatório
                  </button>
                )}
              {can("analysis.run") && (
                <button
                  type="button"
                  disabled={deleting}
                  onClick={() => onRedo(student)}
                  className="inline-flex h-9 items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  <RotateCw size={15} /> Atualizar análise
                </button>
              )}
              {can("students.delete") && student.id !== undefined && (
                <button
                  type="button"
                  onClick={() => void deleteStudent()}
                  disabled={deleting || exporting}
                  className="ml-auto inline-flex h-9 items-center gap-2 rounded-lg border border-slate-200 px-3 text-xs font-medium text-slate-500 hover:border-rose-200 hover:bg-rose-50 hover:text-rose-700 disabled:opacity-50"
                >
                  {deleting ? (
                    <LoaderCircle size={15} className="animate-spin" />
                  ) : (
                    <Trash2 size={15} />
                  )}{" "}
                  Excluir registro
                </button>
              )}
            </div>
          )}
        </div>
        <div className="p-4 sm:p-6">
          {!loading && !error && (
            <dl className="mb-5 flex flex-wrap gap-x-8 gap-y-3 text-xs">
              {student.student_email && (
                <div>
                  <dt className="text-slate-500">E-mail</dt>
                  <dd className="mt-1 break-all text-slate-700">
                    {student.student_email}
                  </dd>
                </div>
              )}
              {(student.updated_at ||
                student.saved_at ||
                student.created_at) && (
                <div>
                  <dt className="text-slate-500">Atualização</dt>
                  <dd className="mt-1 text-slate-700">
                    {formatDate(
                      student.updated_at ||
                        student.saved_at ||
                        student.created_at,
                    )}
                  </dd>
                </div>
              )}
            </dl>
          )}
          {actionError && (
            <div
              className="mb-4 rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800"
              role="alert"
            >
              {actionError}
            </div>
          )}
          {loading ? (
            <div
              className="flex items-center justify-center gap-3 py-20 text-sm text-slate-500"
              role="status"
            >
              <LoaderCircle size={20} className="animate-spin" /> Carregando a
              trajetória completa…
            </div>
          ) : error ? (
            <div className="card p-8 text-center" role="alert">
              <p className="text-sm text-slate-600">{error}</p>
              <button
                type="button"
                onClick={onRetry}
                className="mt-4 text-sm font-medium text-blue-700 hover:underline"
              >
                Tentar novamente
              </button>
            </div>
          ) : student.extracted_content &&
            Object.keys(student.extracted_content).length ? (
            <AnalysisReport data={student.extracted_content} />
          ) : (
            <div className="card border-dashed p-8 text-center text-sm text-slate-500">
              O conteúdo da análise deste registro não está disponível.
            </div>
          )}
        </div>
      </aside>
    </div>,
    document.body,
  );
}
