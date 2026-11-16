import { useEffect, useMemo, useState, type ReactNode } from "react";
import {
  ArrowDownUp,
  BriefcaseBusiness,
  ChevronLeft,
  ChevronRight,
  FileDown,
  GraduationCap,
  Info,
  LoaderCircle,
  RefreshCw,
  Users,
} from "lucide-react";
import { trajettoApi } from "../api/trajetto";
import { Card } from "../components/Card";
import { ReportCharts } from "../components/ReportCharts";
import { downloadBlob, formatDate, sanitizeFilename } from "../lib/utils";
import type {
  CourseReport,
  EmploymentCounts,
  InstitutionalReport,
} from "../types/trajetto";

const emptyCounts: EmploymentCounts = {
  employed: 0,
  unemployed: 0,
  unknown: 0,
};
const number = (value: number) => value.toLocaleString("pt-BR");
const percent = (value: number | null | undefined) =>
  value == null
    ? "—"
    : `${value.toLocaleString("pt-BR", { maximumFractionDigits: 1 })}%`;

export function ReportsPage({ can }: { can: (permission: string) => boolean }) {
  const [report, setReport] = useState<InstitutionalReport | null>(null);
  const [options, setOptions] = useState<{
    courses: string[];
    years: string[];
    total: number;
  }>({ courses: [], years: [], total: 0 });
  const [course, setCourse] = useState("");
  const [year, setYear] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [exportError, setExportError] = useState("");
  const [exporting, setExporting] = useState(false);
  const [version, setVersion] = useState(0);
  const [sort, setSort] = useState<"total" | "course" | "rate">("total");
  const [coursePage, setCoursePage] = useState(1);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError("");
    setExportError("");
    trajettoApi
      .report({ course, year }, controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) {
          setReport(data);
          setOptions({
            courses: data.courses || [],
            years: data.years || [],
            total: data.total_base || 0,
          });
          setCoursePage(1);
        }
      })
      .catch((reason) => {
        if (!controller.signal.aborted) {
          setReport(null);
          setError(reason.message || "Não foi possível preparar o relatório.");
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [course, year, version]);

  async function exportPdf() {
    setExporting(true);
    setExportError("");
    try {
      downloadBlob(
        await trajettoApi.reportPdf({ course, year }),
        `trajetto_relatorio_${sanitizeFilename(course || "todos_os_cursos")}${year ? `_${year}` : ""}.pdf`,
      );
    } catch (reason) {
      setExportError(
        reason instanceof Error
          ? reason.message
          : "Não foi possível preparar o documento.",
      );
    } finally {
      setExporting(false);
    }
  }

  const courses = useMemo(
    () =>
      [...(report?.by_course || [])].sort((a, b) =>
        sort === "course"
          ? a.course.localeCompare(b.course, "pt-BR")
          : sort === "rate"
            ? (b.employment_rate ?? -1) - (a.employment_rate ?? -1) ||
              b.total - a.total
            : b.total - a.total || a.course.localeCompare(b.course, "pt-BR"),
      ),
    [report, sort],
  );
  const counts = report?.employment || emptyCounts;
  const total = report?.total_egressos || 0;
  const active = counts.employed;
  const known = report?.known_status_count || 0;
  const rate = report?.employment_rate;
  const coverage = report?.coverage_rate;
  const pages = Math.max(1, Math.ceil(courses.length / 15));
  const page = Math.min(coursePage, pages);
  const visibleCourses = courses.slice((page - 1) * 15, page * 15);

  return (
    <div className="reports-page">
      <div className="mb-6 flex flex-col justify-between gap-4 lg:flex-row lg:items-end">
        <div className="max-w-3xl">
          <h2 className="page-title">Visão geral</h2>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          <button
            type="button"
            title="Atualizar relatório"
            aria-label="Atualizar relatório"
            disabled={loading}
            onClick={() => setVersion((value) => value + 1)}
            className="action-icon disabled:opacity-40"
          >
            <RefreshCw size={16} className={loading ? "animate-spin" : ""} />
          </button>
          {can("reports.export") && can("reports.read") && (
            <button
              type="button"
              onClick={exportPdf}
              disabled={
                loading || exporting || Boolean(error) || !report || !total
              }
              className="inline-flex h-10 items-center gap-2 rounded-lg bg-blue-700 px-4 text-sm font-medium text-white hover:bg-blue-800 disabled:cursor-not-allowed disabled:opacity-40"
            >
              {exporting ? (
                <LoaderCircle size={16} className="animate-spin" />
              ) : (
                <FileDown size={16} />
              )}{" "}
              Exportar PDF
            </button>
          )}
        </div>
      </div>

      <Card className="report-filters mb-6 p-4 sm:p-5">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-end">
          <label className="block flex-1 text-xs font-medium text-slate-600">
            <span className="mb-2 block">Curso</span>
            <div className="filter-control">
              <select
                aria-label="Curso do relatório"
                value={course}
                onChange={(event) => setCourse(event.target.value)}
              >
                <option value="">Todos os cursos</option>
                {options.courses.map((value) => (
                  <option key={value}>{value}</option>
                ))}
              </select>
            </div>
          </label>
          <label className="block sm:w-48 text-xs font-medium text-slate-600">
            <span className="mb-2 block">Ano de formação</span>
            <div className="filter-control">
              <select
                aria-label="Ano de formação do relatório"
                value={year}
                onChange={(event) => setYear(event.target.value)}
              >
                <option value="">Todos os anos</option>
                {options.years.map((value) => (
                  <option key={value}>{value}</option>
                ))}
              </select>
            </div>
          </label>
          {(course || year) && (
            <button
              type="button"
              onClick={() => {
                setCourse("");
                setYear("");
              }}
              className="h-[42px] shrink-0 px-2 text-xs font-medium text-blue-700 hover:underline"
            >
              Limpar filtros
            </button>
          )}
          <div className="pb-1 text-xs leading-5 text-slate-500 sm:ml-auto sm:text-right">
            {report ? (
              <>
                <strong className="font-medium text-slate-700">
                  {number(options.total)} egressos
                </strong>{" "}
                na base completa
                <br />
                {report.generated_at
                  ? `Dados consolidados em ${formatDate(report.generated_at)}`
                  : "Consolidação dos registros salvos"}
              </>
            ) : loading ? (
              "Preparando dados…"
            ) : (
              "Consolidação indisponível"
            )}
          </div>
        </div>
      </Card>

      {report?.warning && (
        <div
          className="mb-4 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900"
          role="status"
        >
          {report.warning}
        </div>
      )}
      {exportError && (
        <div
          className="mb-4 rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800"
          role="alert"
        >
          {exportError}
        </div>
      )}
      {error ? (
        <Card className="p-10 text-center">
          <p role="alert" className="text-sm text-slate-600">
            {error}
          </p>
          <button
            onClick={() => setVersion((value) => value + 1)}
            className="mt-4 text-sm font-medium text-blue-700 hover:underline"
          >
            Tentar novamente
          </button>
        </Card>
      ) : loading && !report ? (
        <ReportsSkeleton />
      ) : (
        report && (
          <div
            aria-busy={loading}
            className={loading ? "pointer-events-none opacity-50" : ""}
          >
            <div className="mb-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
              <StatCard
                icon={<Users size={18} />}
                label="Egressos"
                value={total}
                note={`${number(courses.length)} ${courses.length === 1 ? "curso" : "cursos"} no recorte`}
              />
              <StatCard
                icon={<BriefcaseBusiness size={18} />}
                label="Atuação profissional identificada"
                value={active}
                tone="text-blue-700 bg-blue-50"
              />
              <StatCard
                icon={<GraduationCap size={18} />}
                label="Continuidade na vida acadêmica"
                value={report.continuidade_academica_identificada || 0}
                note="Estudos após a graduação identificados"
                tone="text-blue-700 bg-blue-50"
              />
              <StatCard
                icon={<Info size={18} />}
                label="Situação profissional não identificada"
                value={counts.unknown}
                tone="text-slate-600 bg-slate-100"
              />
            </div>

            <Card className="mb-5 flex flex-wrap items-center justify-between gap-3 px-5 py-3 text-xs text-slate-600">
              <span>
                Atuação entre situações conhecidas{" "}
                <strong className="ml-2 text-blue-700">{percent(rate)}</strong>
                <span className="ml-2 text-slate-500">
                  ({number(active)}/{number(known)})
                </span>
              </span>
              <span>
                Cobertura{" "}
                <strong className="ml-2 text-blue-700">
                  {percent(coverage)}
                </strong>
                <span className="ml-2 text-slate-500">
                  {number(known)} de {number(total)} situações confirmadas
                </span>
              </span>
            </Card>

            {total > 0 ? (
              <ReportCharts report={report} />
            ) : (
              <Card className="p-10 text-center">
                <Users size={28} className="mx-auto mb-3 text-slate-300" />
                <h3 className="font-medium text-slate-700">
                  Ainda não há registros neste recorte
                </h3>
                <p className="mt-2 text-sm text-slate-500">
                  {course || year
                    ? "Escolha outro curso ou ano de formação."
                    : "Cadastre egressos para visualizar os indicadores."}
                </p>
              </Card>
            )}

            <Card className="mt-5 overflow-hidden">
              <div className="flex flex-col justify-between gap-3 border-b border-slate-200 px-5 py-4 sm:flex-row sm:items-center">
                <div>
                  <h3 className="font-semibold text-slate-900">
                    Acompanhamento por curso
                  </h3>
                  <p className="mt-1 text-xs text-slate-500">
                    {number(courses.length)}{" "}
                    {courses.length === 1
                      ? "curso no recorte"
                      : "cursos no recorte"}
                  </p>
                </div>
                <label className="flex items-center gap-2 text-xs text-slate-500">
                  <ArrowDownUp size={14} /> Ordenar
                  <select
                    aria-label="Ordenar cursos"
                    value={sort}
                    onChange={(event) => {
                      setSort(event.target.value as typeof sort);
                      setCoursePage(1);
                    }}
                    className="rounded-md border border-slate-200 bg-white px-2 py-2 text-slate-700"
                  >
                    <option value="total">Mais egressos</option>
                    <option value="course">Nome do curso</option>
                    <option value="rate">Maior proporção de atuação</option>
                  </select>
                </label>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full min-w-[1050px] text-left text-sm">
                  <caption className="sr-only">
                    Inserção profissional, continuidade acadêmica e relação com a formação por curso
                  </caption>
                  <thead className="border-b border-slate-200 bg-slate-50 text-xs text-slate-500">
                    <tr>
                      {[
                        "Curso",
                        "Egressos",
                        "Atuação identificada",
                        "Desemprego informado",
                        "Situação não identificada",
                        "Continuidade acadêmica",
                        "Atuação relacionada à formação",
                        "Proporção de atuação",
                      ].map((label, index) => (
                        <th
                          scope="col"
                          key={label}
                          className={`px-4 py-3 font-medium ${index ? "text-right" : ""}`}
                        >
                          {label}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {visibleCourses.length ? (
                      visibleCourses.map((item) => (
                        <CourseRow
                          key={item.course}
                          item={item}
                          onSelect={() => setCourse(item.course)}
                        />
                      ))
                    ) : (
                      <tr>
                        <td
                          colSpan={8}
                          className="px-5 py-10 text-center text-slate-500"
                        >
                          Nenhum curso encontrado neste recorte.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
              <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 px-5 py-4">
                <p className="max-w-2xl text-xs leading-5 text-slate-500">
                  A relação com a formação inclui atuação atual relacionada ou parcialmente relacionada.
                </p>
                <div className="flex items-center gap-2">
                  <button
                    disabled={page <= 1}
                    aria-label="Página anterior de cursos"
                    onClick={() => setCoursePage(page - 1)}
                    className="action-icon disabled:opacity-30"
                  >
                    <ChevronLeft size={15} />
                  </button>
                  <span className="text-xs text-slate-500">
                    {page} de {pages}
                  </span>
                  <button
                    disabled={page >= pages}
                    aria-label="Próxima página de cursos"
                    onClick={() => setCoursePage(page + 1)}
                    className="action-icon disabled:opacity-30"
                  >
                    <ChevronRight size={15} />
                  </button>
                </div>
              </div>
            </Card>
          </div>
        )
      )}
    </div>
  );
}

function StatCard({
  icon,
  label,
  value,
  note,
  tone = "text-blue-700 bg-blue-50",
}: {
  icon: ReactNode;
  label: string;
  value: number;
  note?: string;
  tone?: string;
}) {
  return (
    <Card className="p-5">
      <div className="flex items-start justify-between gap-3">
        <span className="text-xs font-medium leading-5 text-slate-600">
          {label}
        </span>
        <span className={`rounded-lg p-2 ${tone}`}>{icon}</span>
      </div>
      <div className="mt-3 text-3xl font-semibold tabular-nums tracking-tight text-slate-900">
        {number(value)}
      </div>
      {note && <p className="mt-2 text-xs leading-5 text-slate-500">{note}</p>}
    </Card>
  );
}

function CourseRow({
  item,
  onSelect,
}: {
  item: CourseReport;
  onSelect: () => void;
}) {
  return (
    <tr className="hover:bg-slate-50/80">
      <th scope="row" className="max-w-[250px] px-4 py-4 font-medium">
        <button
          type="button"
          onClick={onSelect}
          className="text-left text-blue-700 hover:underline"
        >
          {item.course}
        </button>
        <div className="mt-1 text-xs font-normal text-slate-500">
          {percent(
            item.total ? (item.known_status_count / item.total) * 100 : 0,
          )}{" "}
          de cobertura
        </div>
      </th>
      {[
        item.total,
        item.employed,
        item.unemployed,
        item.unknown,
        item.continuidade_academica_identificada,
        item.atuacao_relacionada_formacao,
      ].map((value, index) => (
        <td
          key={index}
          className="px-4 py-4 text-right tabular-nums text-slate-700"
        >
          {number(value)}
        </td>
      ))}
      <td className="px-4 py-4 text-right font-medium tabular-nums text-slate-900">
        {percent(item.employment_rate)}
      </td>
    </tr>
  );
}

function ReportsSkeleton() {
  return (
    <div role="status" aria-label="Preparando relatório" className="space-y-5">
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {Array.from({ length: 4 }, (_, index) => (
          <div
            key={index}
            className="h-40 animate-pulse rounded-xl border border-slate-200 bg-white"
          />
        ))}
      </div>
      <div className="h-12 animate-pulse rounded-xl border border-slate-200 bg-white" />
      <div className="h-80 animate-pulse rounded-xl border border-slate-200 bg-white" />
    </div>
  );
}
