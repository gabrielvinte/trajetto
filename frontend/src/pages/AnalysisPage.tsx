import {
  useEffect,
  useState,
  type FormEvent,
  type ReactElement,
  type ReactNode,
} from "react";
import {
  CircleAlert,
  Plus,
  Play,
  RotateCcw,
  Trash2,
} from "lucide-react";
import { ApiError, trajettoApi } from "../api/trajetto";
import { AnalysisReport } from "../components/AnalysisReport";
import { AnalysisStatusCard } from "../components/AnalysisStatusCard";
import {
  formFromStudent,
  sanitizeFilename,
  validateAnalysisForm,
} from "../lib/utils";
import type {
  AnalysisFormData,
  AnalysisStatus,
  StudentRecord,
} from "../types/trajetto";

interface AnalysisPageProps {
  student?: StudentRecord | null;
  onStudentUpdated?: (student: StudentRecord) => void;
  can?: (permission: string) => boolean;
}

function statusFromStudent(student: StudentRecord): AnalysisStatus {
  const sourceSummary = student.raw_data?.fontes;
  return {
    running: false,
    status: "completed",
    error: null,
    progress: "",
    extracted_content: student.extracted_content || null,
    raw_data: student.raw_data || {},
    source_discovery:
      sourceSummary && typeof sourceSummary === "object" && !Array.isArray(sourceSummary)
        ? (sourceSummary as AnalysisStatus["source_discovery"])
        : Object.fromEntries(
            (student.networks || []).map((name) => [name, { encontrado: true }]),
          ),
    student_data: {
      name: student.student_name || "",
      email: student.student_email || "",
      course: student.course || "",
      graduation_year: String(student.graduation_year || ""),
      social_networks: student.networks || [],
      network_urls: student.network_urls || {},
    },
  };
}

export function AnalysisPage({
  student,
  onStudentUpdated,
  can = () => false,
}: AnalysisPageProps) {
  const [form, setForm] = useState<AnalysisFormData>(() =>
    formFromStudent(student),
  );
  const [analysisId, setAnalysisId] = useState<string | null>(null);
  const [trackingError, setTrackingError] = useState(false);
  const [trackingAttempt, setTrackingAttempt] = useState(0);
  const [status, setStatus] = useState<AnalysisStatus | null>(() =>
    student ? statusFromStudent(student) : null,
  );
  const [loadedStudent, setLoadedStudent] = useState<StudentRecord | null>(
    student || null,
  );
  const [errors, setErrors] = useState<string[]>([]);
  const [notice, setNotice] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const [saving, setSaving] = useState(false);
  const [exporting, setExporting] = useState(false);

  useEffect(() => {
    setForm(formFromStudent(student));
    setLoadedStudent(student || null);
    setAnalysisId(null);
    setTrackingError(false);
    setErrors([]);
    setNotice(null);
    setStatus(student ? statusFromStudent(student) : null);
  }, [student?.id]);

  useEffect(() => {
    if (!analysisId) return;

    const controller = new AbortController();
    let timer: number | undefined;
    let consecutiveFailures = 0;

    const poll = async () => {
      try {
        const current = await trajettoApi.status(analysisId, controller.signal);
        if (controller.signal.aborted) return;
        consecutiveFailures = 0;
        setTrackingError(false);
        setStatus(current);
        if (current.running) timer = window.setTimeout(poll, 1200);
        else setAnalysisId(null);
      } catch (error) {
        if (controller.signal.aborted) return;
        if (error instanceof ApiError && error.status === 404) {
          setStatus({
            running: false,
            status: "failed",
            error: "Esta análise não está mais disponível. Inicie outra para continuar.",
          });
          setAnalysisId(null);
          setTrackingError(false);
          return;
        }
        consecutiveFailures += 1;
        setTrackingError(true);
        if (consecutiveFailures < 3) {
          timer = window.setTimeout(poll, 2500);
        }
      }
    };

    poll();
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [analysisId, trackingAttempt]);

  const busy = starting || Boolean(status?.running) || saving || exporting;
  const completed = Boolean(status?.extracted_content);

  function update<K extends keyof AnalysisFormData>(
    key: K,
    value: AnalysisFormData[K],
  ) {
    setForm((current) => ({ ...current, [key]: value }));
    if (errors.length) setErrors([]);
    if (completed) {
      setStatus(null);
      setNotice(null);
    }
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    const validation = validateAnalysisForm(form);
    if (validation.length) {
      setErrors(validation);
      return;
    }

    setErrors([]);
    setNotice(null);
    setStarting(true);
    setTrackingError(false);
    setStatus({
      running: true,
      status: "queued",
      error: null,
      progress: "Preparando a coleta.",
      student_data: { name: form.student_name.trim() },
    });

    try {
      const response = await trajettoApi.execute(form);
      setAnalysisId(response.analysis_id);
    } catch (error) {
      setStatus({
        running: false,
        status: "start_failed",
        error:
          error instanceof Error ? error.message : "Falha ao iniciar análise.",
        student_data: { name: form.student_name },
      });
    } finally {
      setStarting(false);
    }
  }

  async function clearAll() {
    setForm(formFromStudent(null));
    setAnalysisId(null);
    setTrackingError(false);
    setStatus(null);
    setLoadedStudent(null);
    setErrors([]);
    setNotice(null);
    await trajettoApi.clear().catch(() => undefined);
  }

  function resultPayload() {
    if (status?.analysis_id && status.source_payload_available) {
      return {
        analysis_id: status.analysis_id,
        id: loadedStudent?.id || undefined,
        remote_id: loadedStudent?.remote_id || undefined,
      };
    }
    const result = status?.student_data;
    const networkUrls = result?.network_urls || {};
    return {
      id: loadedStudent?.id || undefined,
      remote_id: loadedStudent?.remote_id || undefined,
      student_name: result?.name || form.student_name.trim(),
      student_email: result?.email ?? form.student_email.trim(),
      course: result?.course ?? form.course.trim(),
      graduation_year: result?.graduation_year ?? form.graduation_year.trim(),
      networks:
        result?.social_networks || Object.keys(networkUrls),
      network_urls: networkUrls,
      extracted_content: status?.extracted_content,
      raw_data: status?.raw_data || {},
    };
  }

  async function save() {
    if (!status?.extracted_content) return;
    setSaving(true);
    setErrors([]);
    try {
      const response = await trajettoApi.save(resultPayload());
      if (response.student) {
        setLoadedStudent(response.student);
        onStudentUpdated?.(response.student);
      }
      setNotice(
        response.storage_status === "supabase"
          ? "Resultado salvo com sucesso."
          : response.storage_status === "local-fallback"
            ? "Resultado salvo neste computador. A sincronização com a base central está indisponível no momento."
            : "Resultado salvo com sucesso.",
      );
    } catch (error) {
      setErrors([
        error instanceof Error ? error.message : "Falha ao salvar resultado.",
      ]);
    } finally {
      setSaving(false);
    }
  }

  async function exportPdf() {
    if (!status?.extracted_content) return;
    setExporting(true);
    setErrors([]);
    try {
      const blob =
        !status.analysis_id && loadedStudent?.id
          ? await trajettoApi.studentPdf(loadedStudent.id)
          : await trajettoApi.analysisPdf(resultPayload());
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `trajetto_${sanitizeFilename(status.student_data?.name)}.pdf`;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(url);
    } catch (error) {
      setErrors([
        error instanceof Error ? error.message : "Falha ao exportar PDF.",
      ]);
    } finally {
      setExporting(false);
    }
  }

  return (
    <div>
      <div className="mb-5">
        <h2 className="page-title">Análise de trajetória</h2>
      </div>

      {errors.length > 0 && (
        <div
          role="alert"
          className="mb-5 flex gap-3 rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800"
        >
          <CircleAlert aria-hidden="true" className="mt-0.5 shrink-0" size={18} />
          <div className="space-y-1">
            {errors.map((error) => (
              <div key={error}>{error}</div>
            ))}
          </div>
        </div>
      )}

      {notice && (
        <div
          role="status"
          className="mb-5 rounded-lg border border-slate-200 bg-white p-4 text-sm text-slate-700"
        >
          {notice}
        </div>
      )}

      <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_360px]">
        <div className="card p-5 sm:p-6 lg:p-7">
          <form onSubmit={submit}>
            <fieldset disabled={busy} className="min-w-0 space-y-6">
              <FormSection title="Dados do egresso">
                <div className="grid gap-4 md:grid-cols-2">
                  <Field label="Nome completo *">
                    <input
                      value={form.student_name}
                      onChange={(e) => update("student_name", e.target.value)}
                      aria-required="true"
                      maxLength={120}
                    />
                  </Field>
                  <Field label="E-mail (opcional)">
                    <input
                      value={form.student_email}
                      onChange={(e) => update("student_email", e.target.value)}
                      type="email"
                      maxLength={254}
                    />
                  </Field>
                  <Field label="Curso *">
                    <input
                      value={form.course}
                      onChange={(e) => update("course", e.target.value)}
                      aria-required="true"
                      maxLength={200}
                    />
                  </Field>
                  <Field label="Ano de formação *">
                    <input
                      value={form.graduation_year}
                      onChange={(e) => update("graduation_year", e.target.value)}
                      aria-required="true"
                      inputMode="numeric"
                      maxLength={4}
                    />
                  </Field>
                </div>
              </FormSection>

              <FormSection
                title="Perfis públicos"
                description="Informe pelo menos um perfil do LinkedIn ou do Lattes."
              >
                <div className="grid gap-4 md:grid-cols-2">
                  <Field label="LinkedIn" hint="Link do perfil ou nome de usuário.">
                    <input
                      value={form.linkedin_url}
                      onChange={(e) => update("linkedin_url", e.target.value)}
                      placeholder="https://www.linkedin.com/in/usuario"
                    />
                  </Field>
                  <Field
                    label="Currículo Lattes"
                    hint="Link do currículo ou ID de 16 dígitos."
                  >
                    <input
                      value={form.lattes_url}
                      onChange={(e) => update("lattes_url", e.target.value)}
                      placeholder="https://lattes.cnpq.br/…"
                    />
                  </Field>
                </div>
              </FormSection>

              <FormSection
                title="Perfis complementares"
                action={
                  <button
                    type="button"
                    disabled={form.additional_networks.length >= 10}
                    onClick={() =>
                      update("additional_networks", [
                        ...form.additional_networks,
                        { name: "", url: "" },
                      ])
                    }
                    className="inline-flex h-9 shrink-0 items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 disabled:opacity-50"
                  >
                    <Plus size={14} /> Adicionar perfil
                  </button>
                }
              >
                {form.additional_networks.length > 0 && (
                  <div className="space-y-3">
                    {form.additional_networks.map((network, index) => (
                      <div
                        key={index}
                        className="grid gap-3 rounded-xl border border-slate-200 bg-slate-50 p-3 md:grid-cols-[.7fr_1.3fr_auto] animate-card-in"
                      >
                        <Field label="Rede / fonte">
                          <input
                            value={network.name}
                            onChange={(e) =>
                              update(
                                "additional_networks",
                                form.additional_networks.map((item, itemIndex) =>
                                  itemIndex === index
                                    ? { ...item, name: e.target.value }
                                    : item,
                                ),
                              )
                            }
                            placeholder="Ex: GitHub"
                          />
                        </Field>
                        <Field label="Link do perfil">
                          <input
                            value={network.url}
                            onChange={(e) =>
                              update(
                                "additional_networks",
                                form.additional_networks.map((item, itemIndex) =>
                                  itemIndex === index
                                    ? { ...item, url: e.target.value }
                                    : item,
                                ),
                              )
                            }
                            placeholder="https://..."
                          />
                        </Field>
                        <button
                          type="button"
                          onClick={() =>
                            update(
                              "additional_networks",
                              form.additional_networks.filter(
                                (_, itemIndex) => itemIndex !== index,
                              ),
                            )
                          }
                          className="mt-[25px] grid size-11 place-items-center rounded-lg border border-slate-200 bg-white text-slate-400 transition-colors hover:border-rose-200 hover:bg-rose-50 hover:text-rose-600"
                          aria-label="Remover fonte"
                        >
                          <Trash2 size={16} />
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </FormSection>

              <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
                <button
                  type="button"
                  onClick={clearAll}
                  className="inline-flex h-10 items-center justify-center gap-2 rounded-lg border border-slate-200 bg-white px-4 text-sm font-medium text-slate-600 transition-colors hover:bg-slate-50"
                >
                  <RotateCcw size={16} /> Limpar
                </button>
                <button
                  type="submit"
                  className="inline-flex h-10 items-center justify-center gap-2 rounded-lg bg-[var(--cest-blue)] px-5 text-sm font-medium text-white transition-colors hover:bg-[var(--cest-blue-hover)] disabled:cursor-wait disabled:opacity-60"
                >
                  <Play size={16} />{" "}
                  {status?.running ? "Analisando…" : "Iniciar análise"}
                </button>
              </div>
            </fieldset>
          </form>
        </div>

        <AnalysisStatusCard
          status={status}
          trackingError={trackingError}
          onRetryTracking={() => {
            setTrackingError(false);
            setTrackingAttempt((attempt) => attempt + 1);
          }}
          onSave={save}
          onExportPdf={exportPdf}
          saving={saving}
          exporting={exporting}
          canSave={can("students.write")}
          canExport={can("reports.export")}
        />
      </div>

      {status?.extracted_content && (
        <AnalysisReport data={status.extracted_content} />
      )}
    </div>
  );
}

function FormSection({
  title,
  description,
  action,
  children,
}: {
  title: string;
  description?: string;
  action?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="border-b border-slate-200 pb-5 last:border-b-0">
      <div className={`flex items-center justify-between gap-3 ${children ? "mb-4" : ""}`}>
        <div>
          <h3 className="font-semibold text-slate-900">{title}</h3>
          {description && (
            <p className="mt-1 text-sm text-slate-600">{description}</p>
          )}
        </div>
        {action}
      </div>
      {children}
    </section>
  );
}

function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: ReactElement;
}) {
  return (
    <label className="block text-sm font-medium text-slate-700">
      <span className="mb-2 block">{label}</span>
      <div className="field-control">{children}</div>
      {hint && (
        <span className="mt-1.5 block text-xs font-normal leading-4 text-slate-600">
          {hint}
        </span>
      )}
    </label>
  );
}
