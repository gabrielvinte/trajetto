import { useEffect, useRef, useState } from "react";
import {
  ChevronLeft,
  ChevronRight,
  RefreshCw,
  Search,
  SlidersHorizontal,
  Users,
} from "lucide-react";
import { trajettoApi } from "../api/trajetto";
import { StudentDrawer } from "../components/StudentDrawer";
import { Card } from "../components/Card";
import type {
  EmploymentStatus,
  StudentFilters,
  StudentPage,
  StudentRecord,
} from "../types/trajetto";

interface BaseEgressosPageProps {
  initialQuery?: string;
  onRedo: (student: StudentRecord) => void;
  can: (permission: string) => boolean;
}

const employmentOptions: Array<{ value: EmploymentStatus; label: string }> = [
  { value: "employed", label: "Atuação profissional identificada" },
  { value: "unemployed", label: "Desemprego informado" },
  { value: "unknown", label: "Situação não identificada" },
];
const number = (value: number) => value.toLocaleString("pt-BR");

export function BaseEgressosPage({
  initialQuery = "",
  onRedo,
  can,
}: BaseEgressosPageProps) {
  const [query, setQuery] = useState(initialQuery);
  const [filters, setFilters] = useState<StudentFilters>({
    page: 1,
    page_size: 25,
    q: initialQuery,
  });
  const [expandedFilters, setExpandedFilters] = useState(false);
  const [data, setData] = useState<StudentPage | null>(null);
  const [options, setOptions] = useState<{
    courses: string[];
    years: string[];
    total: number;
  }>({ courses: [], years: [], total: 0 });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [version, setVersion] = useState(0);
  const [selected, setSelected] = useState<StudentRecord | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState("");
  const details = useRef<AbortController | null>(null);

  useEffect(() => setQuery(initialQuery), [initialQuery]);
  useEffect(() => {
    const timer = window.setTimeout(
      () =>
        setFilters((current) =>
          current.q === query.trim()
            ? current
            : { ...current, q: query.trim(), page: 1 },
        ),
      350,
    );
    return () => window.clearTimeout(timer);
  }, [query]);
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError("");
    trajettoApi
      .students(filters, controller.signal)
      .then((result) => {
        if (controller.signal.aborted) return;
        setData(result);
        setOptions({
          courses: result.courses,
          years: result.years,
          total: result.total_base,
        });
      })
      .catch((reason) => {
        if (controller.signal.aborted) return;
        setData(null);
        setError(
          reason.message || "Não foi possível carregar a base de egressos.",
        );
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [filters, version]);
  useEffect(() => () => details.current?.abort(), []);

  function changeFilters(change: Partial<StudentFilters>) {
    setFilters((current) => ({ ...current, ...change, page: 1 }));
  }
  function clearFilters() {
    setQuery("");
    setFilters({ q: "", page: 1, page_size: filters.page_size || 25 });
  }
  function closeDetails() {
    details.current?.abort();
    setSelected(null);
    setDetailError("");
  }
  async function openStudent(student: StudentRecord) {
    if (student.id === undefined) return;
    details.current?.abort();
    const controller = new AbortController();
    details.current = controller;
    setDetailLoading(true);
    setDetailError("");
    setSelected(student);
    try {
      const full = await trajettoApi.student(student.id, controller.signal);
      if (!controller.signal.aborted) setSelected(full);
    } catch (reason) {
      if (!controller.signal.aborted)
        setDetailError(
          reason instanceof Error
            ? reason.message
            : "Não foi possível abrir este registro.",
        );
    } finally {
      if (!controller.signal.aborted) setDetailLoading(false);
    }
  }
  function deleted(id: string | number) {
    setSelected((current) =>
      String(current?.id) === String(id) ? null : current,
    );
    setNotice("Registro excluído.");
    setVersion((current) => current + 1);
  }

  const page = data?.page || 1;
  const pageSize = data?.page_size || Number(filters.page_size) || 25;
  const start = data?.total ? (page - 1) * pageSize + 1 : 0;
  const end = data ? Math.min(page * pageSize, data.total) : 0;
  const extraFilters =
    Number(Boolean(filters.year)) + Number(Boolean(filters.employment));
  const hasFilters = Boolean(
    query || filters.course || extraFilters || filters.relation,
  );
  const resultLabel = hasFilters ? "encontrado" : "egresso";

  return (
    <div>
      <div className="mb-6 flex items-center justify-between gap-4">
        <div>
          <h2 className="page-title">Base de egressos</h2>
          <p className="mt-2 text-sm text-slate-500">
            {number(options.total)}{" "}
            {options.total === 1 ? "registro" : "registros"}
          </p>
        </div>
        <button
          type="button"
          onClick={() => setVersion((value) => value + 1)}
          disabled={loading}
          className="action-icon disabled:opacity-40"
          aria-label="Atualizar base"
          title="Atualizar base"
        >
          <RefreshCw size={16} className={loading ? "animate-spin" : ""} />
        </button>
      </div>

      <Card className="mb-5 p-4">
        <div className="flex flex-wrap items-center gap-3">
          <div className="relative min-w-[180px] flex-1">
            <Search
              className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400"
              size={16}
            />
            <input
              aria-label="Buscar na base de egressos"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Buscar egresso"
              className="h-[42px] w-full rounded-lg border border-slate-300 bg-white pl-9 pr-3 text-sm outline-none focus:border-blue-400"
            />
          </div>
          <div className="filter-control min-w-[180px] flex-1 sm:max-w-[280px]">
            <select
              aria-label="Filtrar por curso"
              value={filters.course || ""}
              onChange={(event) =>
                changeFilters({ course: event.target.value })
              }
            >
              <option value="">Todos os cursos</option>
              {options.courses.map((course) => (
                <option key={course}>{course}</option>
              ))}
            </select>
          </div>
          <button
            type="button"
            onClick={() => setExpandedFilters((current) => !current)}
            aria-expanded={expandedFilters}
            aria-controls="student-filters"
            className="inline-flex h-[42px] items-center gap-2 rounded-lg border border-slate-300 px-3 text-sm text-slate-600 hover:bg-slate-50"
          >
            <SlidersHorizontal size={15} /> Filtros
            {extraFilters > 0 && (
              <span className="rounded-full bg-blue-50 px-1.5 text-xs text-blue-700">
                {extraFilters}
              </span>
            )}
          </button>
          {hasFilters && (
            <button
              type="button"
              onClick={clearFilters}
              className="px-1 text-xs font-medium text-blue-700 hover:underline"
            >
              Limpar
            </button>
          )}
        </div>
        {expandedFilters && (
          <div
            id="student-filters"
            className="mt-4 grid gap-4 border-t border-slate-100 pt-4 sm:grid-cols-2"
          >
            <label className="text-xs font-medium text-slate-600">
              Ano de formação
              <div className="filter-control mt-2">
                <select
                  aria-label="Filtrar por ano de formação"
                  value={filters.year || ""}
                  onChange={(event) =>
                    changeFilters({ year: event.target.value })
                  }
                >
                  <option value="">Todos os anos</option>
                  {options.years.map((year) => (
                    <option key={year}>{year}</option>
                  ))}
                </select>
              </div>
            </label>
            <label className="text-xs font-medium text-slate-600">
              Situação profissional
              <div className="filter-control mt-2">
                <select
                  aria-label="Filtrar por situação profissional"
                  value={filters.employment || ""}
                  onChange={(event) =>
                    changeFilters({ employment: event.target.value })
                  }
                >
                  <option value="">Todas as situações</option>
                  {employmentOptions.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
              </div>
            </label>
          </div>
        )}
      </Card>

      {data?.warning && (
        <div
          role="status"
          className="mb-4 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900"
        >
          {data.warning}
        </div>
      )}
      {notice && (
        <div
          role="status"
          className="mb-4 rounded-lg border border-slate-200 bg-white p-3 text-sm text-slate-700"
        >
          {notice}
        </div>
      )}

      <Card className="overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-5 py-4">
          <p className="text-sm text-slate-600" aria-live="polite">
            {loading
              ? "Carregando…"
              : `${number(data?.total || 0)} ${resultLabel}${data?.total === 1 ? "" : "s"}`}
          </p>
          <label className="flex items-center gap-2 text-xs text-slate-500">
            Por página
            <select
              aria-label="Registros por página"
              value={filters.page_size || 25}
              onChange={(event) =>
                changeFilters({ page_size: Number(event.target.value) })
              }
              className="rounded-md border border-slate-200 bg-white px-2 py-1.5"
            >
              {[25, 50, 100].map((size) => (
                <option key={size}>{size}</option>
              ))}
            </select>
          </label>
        </div>
        {error ? (
          <div className="p-10 text-center" role="alert">
            <p className="text-sm text-slate-600">{error}</p>
            <button
              type="button"
              className="mt-4 text-sm font-medium text-blue-700 hover:underline"
              onClick={() => setVersion((value) => value + 1)}
            >
              Tentar novamente
            </button>
          </div>
        ) : (
          <div
            aria-busy={loading}
            className={loading && data ? "opacity-50" : ""}
          >
            <div
              aria-hidden="true"
              className="hidden grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)_84px_92px] items-center gap-5 border-b border-slate-100 bg-slate-50/70 px-5 py-3 text-xs font-medium text-slate-500 md:grid"
            >
              <span>Egresso</span>
              <span>Curso</span>
              <span>Formação</span>
              <span />
            </div>
            <ul
              className="divide-y divide-slate-100"
              aria-label="Egressos cadastrados"
            >
              {loading && !data ? (
                Array.from({ length: 6 }, (_, index) => (
                  <li key={index} aria-hidden="true" className="px-5 py-6">
                    <div className="h-5 animate-pulse rounded bg-slate-100" />
                  </li>
                ))
              ) : data?.students.length ? (
                data.students.map((student, index) => (
                  <li key={String(student.id ?? index)}>
                    <button
                      type="button"
                      onClick={() => void openStudent(student)}
                      disabled={student.id === undefined}
                      aria-label={`Ver perfil de ${student.student_name || "egresso"}`}
                      className="group grid w-full grid-cols-[minmax(0,1fr)_24px] items-center gap-x-4 gap-y-1 px-5 py-5 text-left transition-colors hover:bg-slate-50 focus-visible:bg-blue-50 focus-visible:!outline-offset-[-3px] md:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)_84px_92px] md:gap-5"
                    >
                      <span className="min-w-0 break-words text-sm font-medium text-slate-900 group-hover:text-blue-700">
                        {student.student_name || "Nome não informado"}
                      </span>
                      <span className="col-start-1 min-w-0 break-words text-xs leading-5 text-slate-500 md:col-auto md:text-sm">
                        {student.course || "Curso não informado"}
                        <span className="md:hidden">
                          {student.graduation_year
                            ? ` · ${student.graduation_year}`
                            : ""}
                        </span>
                      </span>
                      <span className="hidden text-sm tabular-nums text-slate-500 md:block">
                        {student.graduation_year || "—"}
                      </span>
                      <span className="col-start-2 row-start-1 row-span-2 inline-flex items-center justify-end gap-1 text-blue-700 md:col-auto md:row-auto md:row-span-1">
                        <span className="hidden text-xs font-medium md:inline">
                          Ver perfil
                        </span>
                        <ChevronRight size={16} />
                      </span>
                    </button>
                  </li>
                ))
              ) : (
                <li className="px-5 py-14 text-center">
                  <Users size={26} className="mx-auto mb-3 text-slate-300" />
                  <p className="text-sm font-medium text-slate-700">
                    Nenhum egresso encontrado
                  </p>
                  <p className="mt-2 text-xs text-slate-500">
                    {hasFilters
                      ? "Ajuste a busca ou os filtros."
                      : "Os registros salvos aparecerão aqui."}
                  </p>
                </li>
              )}
            </ul>
          </div>
        )}
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 px-5 py-4">
          <p
            className="text-xs tabular-nums text-slate-500"
            hidden={Boolean(error)}
          >
            {number(start)}–{number(end)} de {number(data?.total || 0)}
          </p>
          <div className="flex items-center gap-3">
            <button
              type="button"
              aria-label="Página anterior de egressos"
              disabled={loading || Boolean(error) || page <= 1}
              onClick={() =>
                setFilters((current) => ({ ...current, page: page - 1 }))
              }
              className="action-icon disabled:opacity-30"
            >
              <ChevronLeft size={16} />
            </button>
            <span className="text-xs tabular-nums text-slate-600">
              {page} / {Math.max(1, data?.total_pages || 1)}
            </span>
            <button
              type="button"
              aria-label="Próxima página de egressos"
              disabled={
                loading || Boolean(error) || page >= (data?.total_pages || 1)
              }
              onClick={() =>
                setFilters((current) => ({ ...current, page: page + 1 }))
              }
              className="action-icon disabled:opacity-30"
            >
              <ChevronRight size={16} />
            </button>
          </div>
        </div>
      </Card>
      <StudentDrawer
        student={selected}
        loading={detailLoading}
        error={detailError}
        can={can}
        onClose={closeDetails}
        onRetry={() => selected && void openStudent(selected)}
        onRedo={(student) => {
          closeDetails();
          onRedo(student);
        }}
        onDeleted={deleted}
      />
    </div>
  );
}
