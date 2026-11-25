import { ChevronDown, GraduationCap } from "lucide-react";
import { useState, type ReactNode } from "react";
import type { ExtractedContent } from "../types/trajetto";
import { Card } from "./Card";

function present(value: unknown) {
  return value !== undefined && value !== null && String(value).trim() !== "";
}

function text(value: unknown, fallback = "Não identificado") {
  return present(value) ? String(value) : fallback;
}

export function AnalysisReport({ data }: { data: ExtractedContent }) {
  const collectedAt = data.consulta_fontes_em ? new Date(data.consulta_fontes_em) : null;
  return (
    <section className="mt-8 card overflow-hidden animate-card-in">
      <header className="border-b border-slate-200 px-5 py-6 sm:px-7">
        <div className="text-xs font-medium uppercase tracking-[0.1em] text-blue-700">
          Relatório individual
        </div>
        <h2 className="mt-2 text-2xl font-semibold tracking-tight text-slate-900 sm:text-3xl">
          {text(data.nome, "Egresso")}
        </h2>
        <p className="mt-2 text-sm text-slate-600">
          <span className="font-medium text-slate-800">
            {text(data.cargo_atual, "Atuação atual não identificada")}
          </span>
          {present(data.empresa_atual) && <> · {text(data.empresa_atual)}</>}
        </p>
        {collectedAt && !Number.isNaN(collectedAt.getTime()) && (
          <p className="mt-3 text-xs text-slate-500">
            Fontes consultadas em {collectedAt.toLocaleString("pt-BR", { timeZone: "America/Sao_Paulo" })}.
          </p>
        )}
      </header>

      <div className="grid gap-3 border-b border-slate-200 bg-slate-50 p-5 sm:grid-cols-2 lg:grid-cols-3 sm:p-6">
        <Summary
          label="Situação profissional"
          value={text(data.situacao_profissional_atual)}
        />
        <Summary
          label="Curso no CEST"
          value={text(
            data.curso_institucional,
            text(data.formacao, "Não informado"),
          )}
        />
        <Summary
          label="Tipo de organização"
          value={text(data.sugestao_organizacao?.tipo || data.tipo_organizacao_atual)}
          detail={data.sugestao_organizacao && "Sugestão do agente · sem fonte confirmada"}
        />
        <Summary
          label="Trajetória e formação recebida"
          value={text(data.classificacao_relacao_formacao)}
        />
        <Summary
          label="Atuação atual e formação recebida"
          value={text(data.atuacao_atual_relacao_formacao)}
        />
        <Summary
          label="Primeiro registro e graduação"
          value={text(data.momento_insercao_profissional)}
        />
      </div>

      <div className="space-y-8 p-5 sm:p-7">
        {!data.acompanhamento_versao && (
          <p className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm leading-6 text-amber-900">
            Relatório gerado com critérios anteriores. Atualize a análise para revisar as informações e suas evidências.
          </p>
        )}
        <Section title="Síntese da trajetória">
          <Card className="p-5">
            <p className="text-sm leading-7 text-slate-700">
              {text(
                data.resumo_trajetoria,
                "Não foi possível produzir uma síntese com os dados disponíveis.",
              )}
            </p>
          </Card>
        </Section>

        <Section title="Inserção profissional">
          <div className="grid gap-4 lg:grid-cols-2">
            <InfoPanel
              label="Situação atual"
              title={text(data.situacao_profissional_atual)}
              body={text(
                data.insercao_profissional,
                "Não foi possível caracterizar a inserção profissional.",
              )}
            />
            <InfoPanel
              label="Atuação atual"
              title={text(data.cargo_atual, "Cargo não identificado")}
              body={text(data.empresa_atual, "Empresa não identificada")}
            />
          </div>
          {(present(data.modalidade_profissional) || present(data.regime_trabalho) || present(data.primeiro_emprego) || present(data.ano_primeiro_emprego_calculado)) && (
            <dl className="mt-4 grid gap-4 rounded-xl border border-slate-200 bg-slate-50 p-5 sm:grid-cols-3">
              {present(data.modalidade_profissional) && <Detail label="Modalidade de atuação" value={data.modalidade_profissional} />}
              {present(data.regime_trabalho) && <Detail label="Dedicação informada" value={data.regime_trabalho} />}
              {present(data.primeiro_emprego) && <Detail label="Primeira experiência identificada" value={data.primeiro_emprego} />}
              {present(data.ano_primeiro_emprego_calculado) && <Detail label="Início do histórico disponível" value={data.ano_primeiro_emprego_calculado} />}
            </dl>
          )}
        </Section>

        <Section title="Comparação entre a atuação do egresso e a formação recebida">
          <div className="grid gap-4 lg:grid-cols-[1.2fr_.8fr]">
            <Card className="p-5">
              <div className="mb-3 inline-flex rounded-full border border-blue-200 bg-blue-50 px-2.5 py-1 text-xs font-medium text-blue-700">
                {text(data.classificacao_relacao_formacao)}
              </div>
              <p className="text-sm leading-7 text-slate-700">
                {text(
                  data.relacao_graduacao_mercado,
                  "Os dados não permitem caracterizar a relação entre formação e atuação profissional.",
                )}
              </p>
            </Card>
            <Card className="p-5">
              <div className="mb-3 text-xs font-medium uppercase tracking-[0.08em] text-slate-400">
                Evidências observadas
              </div>
              <BulletList
                items={data.evidencias_relacao_formacao}
                empty="Não foram identificadas evidências suficientes."
              />
            </Card>
          </div>
        </Section>

        <Section title="Trajetória profissional">
          {present(data.desenvolvimento_profissional) && (
            <p className="mb-4 text-sm leading-7 text-slate-600">{data.desenvolvimento_profissional}</p>
          )}
          <CareerTimeline items={data.historico_profissional || []} />
        </Section>

        <Section title="Continuidade na vida acadêmica">
          <div className="grid gap-4 lg:grid-cols-[1.15fr_.85fr]">
            <Card className="p-5">
              <div className="mb-5 flex items-start gap-3 rounded-xl border border-blue-100 bg-blue-50 p-4">
                <div className="grid size-9 shrink-0 place-items-center rounded-lg bg-blue-700 text-white">
                  <GraduationCap size={18} />
                </div>
                <div>
                  <div className="text-[10px] font-medium uppercase tracking-[0.08em] text-blue-700">
                    Graduação de referência
                  </div>
                  <div className="mt-1 font-medium text-slate-900">
                    {text(
                      data.curso_institucional || data.formacao,
                      "Curso do CEST não informado",
                    )}
                  </div>
                  <div className="mt-1 text-sm text-slate-600">
                    Centro Universitário Santa Terezinha (CEST)
                  </div>
                  {present(data.ano_formacao_institucional) && (
                    <div className="mt-1 text-xs text-slate-500">
                      Ano de formação no cadastro: {text(data.ano_formacao_institucional)}
                    </div>
                  )}
                </div>
              </div>
              <div className="text-xs font-medium uppercase tracking-[0.08em] text-slate-400">
                Outras formações
              </div>
              <div className="mt-3 space-y-3">
                {(data.formacoes_detectadas || []).length ? (
                  data.formacoes_detectadas?.map((item, index) => (
                    <div
                      key={`${item.curso}-${index}`}
                      className="rounded-xl border border-slate-200 bg-slate-50 p-4"
                    >
                      <div className="font-medium text-slate-900">
                        {text(item.curso, "Formação")}
                      </div>
                      <div className="mt-1 text-sm text-slate-600">
                        {text(item.instituicao, "Instituição não identificada")}
                      </div>
                      {present(item.periodo) && (
                        <div className="mt-1 text-xs text-slate-500">
                          {text(item.periodo)}
                        </div>
                      )}
                      {present(item.descricao) && (
                        <p className="mt-3 text-sm leading-6 text-slate-600">
                          {text(item.descricao)}
                        </p>
                      )}
                    </div>
                  ))
                ) : (
                  <EmptyText text="Nenhuma formação adicional foi identificada." />
                )}
              </div>
            </Card>

            <Card className="p-5">
              {Array.isArray(data.cursos_complementares) && (
                <>
                  <div className="text-xs font-medium uppercase tracking-[0.08em] text-slate-600">
                    Cursos complementares
                  </div>
                  <TagList
                    items={data.cursos_complementares}
                    empty="A coleta do LinkedIn não retornou cursos complementares."
                  />
                  <div className="my-5 h-px bg-slate-100" />
                </>
              )}
              <div className="text-xs font-medium uppercase tracking-[0.08em] text-slate-400">
                Certificações
              </div>
              <TagList
                items={data.certificacoes}
                empty="Nenhuma certificação foi identificada."
              />
              <div className="my-5 h-px bg-slate-100" />
              <div className="text-xs font-medium uppercase tracking-[0.08em] text-slate-400">
                Estudos após a graduação
              </div>
              {present(data.situacao_pos_graduacao) && (
                <div className="mt-3 inline-flex rounded-full bg-blue-50 px-3 py-1 text-xs font-medium text-blue-800">
                  Pós-graduação: {data.situacao_pos_graduacao}
                </div>
              )}
              <p className="mt-3 text-sm leading-7 text-slate-700">
                {text(
                  data.continuidade_formativa,
                  "As fontes consultadas não documentam estudos após a graduação.",
                )}
              </p>
            </Card>
          </div>
        </Section>

        <Section title="Registro profissional">
          <Card className="p-5">
            <p className="text-sm leading-7 text-slate-700">
              {text(data.registro_profissional, "As fontes consultadas não documentam inscrição em conselho profissional.")}
            </p>
          </Card>
        </Section>

        <Section title="Síntese para acompanhamento">
          <Card className="border-blue-100 bg-blue-50 p-5">
            <p className="text-sm leading-7 text-slate-700">
              {text(
                data.conclusao_institucional,
                "Os dados disponíveis não permitem uma conclusão institucional mais específica.",
              )}
            </p>
          </Card>
        </Section>

        <EvidenceAccordion data={data} />
      </div>
    </section>
  );
}

function Detail({ label, value }: { label: string; value: unknown }) {
  return (
    <div>
      <dt className="text-xs text-slate-500">{label}</dt>
      <dd className="mt-1 text-sm font-medium text-slate-800">{text(value)}</dd>
    </div>
  );
}

function Summary({ label, value, detail }: { label: string; value: string; detail?: string }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4">
      <div className="text-[10px] font-medium uppercase tracking-[0.08em] text-slate-400">
        {label}
      </div>
      <div className="mt-2 text-sm font-medium leading-5 text-slate-900">
        {value}
      </div>
      {detail && <p className="mt-1 text-xs text-slate-600">{detail}</p>}
    </div>
  );
}

function Section({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <section>
      <h3 className="mb-4 text-lg font-semibold text-slate-900">{title}</h3>
      {children}
    </section>
  );
}

function InfoPanel({
  label,
  title,
  body,
}: {
  label: string;
  title: string;
  body: string;
}) {
  return (
    <Card className="p-5">
      <div className="text-[10px] font-medium uppercase tracking-[0.08em] text-slate-400">
        {label}
      </div>
      <div className="mt-2 text-base font-medium text-slate-900">{title}</div>
      <p className="mt-3 text-sm leading-7 text-slate-600">{body}</p>
    </Card>
  );
}

function CareerTimeline({
  items,
}: {
  items: NonNullable<ExtractedContent["historico_profissional"]>;
}) {
  if (!items.length)
    return (
      <EmptyText text="Nenhuma experiência profissional foi identificada." />
    );
  return (
    <Card className="p-5">
      <div className="relative ml-1 border-l border-slate-200 pl-6">
        {items.map((item, index) => (
          <article
            key={`${item.cargo}-${item.empresa}-${index}`}
            className="relative pb-7 last:pb-0"
          >
            <span className="absolute -left-[29px] top-1 size-2.5 rounded-full bg-blue-700" />
            <div className="flex flex-col justify-between gap-2 sm:flex-row">
              <div>
                <div className="font-medium text-slate-900">
                  {text(item.cargo, "Experiência profissional")}
                </div>
                <div className="mt-1 text-sm text-blue-700">
                  {text(item.empresa, "Organização não identificada")}
                </div>
              </div>
              <div className="text-left sm:text-right">
                {present(item.periodo) && (
                  <div className="text-xs font-medium text-slate-600">
                    {text(item.periodo)}
                  </div>
                )}
                {present(item.duracao_aproximada) && (
                  <div className="mt-1 text-xs text-slate-400">
                    {text(item.duracao_aproximada)}
                  </div>
                )}
              </div>
            </div>
            {present(item.descricao) && (
              <p className="mt-3 text-sm leading-6 text-slate-600">
                {text(item.descricao)}
              </p>
            )}
          </article>
        ))}
      </div>
    </Card>
  );
}

function BulletList({ items, empty }: { items?: string[]; empty: string }) {
  if (!items?.length) return <EmptyText text={empty} />;
  return (
    <ul className="space-y-2">
      {items.map((item, index) => (
        <li
          key={`${item}-${index}`}
          className="flex gap-3 text-sm leading-6 text-slate-600"
        >
          <span className="mt-2 size-1.5 shrink-0 rounded-full bg-blue-700" />
          <span>{item}</span>
        </li>
      ))}
    </ul>
  );
}

function TagList({ items, empty }: { items?: string[]; empty: string }) {
  if (!items?.length)
    return (
      <div className="mt-3">
        <EmptyText text={empty} />
      </div>
    );
  return (
    <div className="mt-3 flex flex-wrap gap-2">
      {items.map((item, index) => (
        <span
          key={`${item}-${index}`}
          className="rounded-full border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs text-slate-700"
        >
          {item}
        </span>
      ))}
    </div>
  );
}

function EmptyText({ text: label }: { text: string }) {
  return (
    <p className="rounded-xl border border-dashed border-slate-200 bg-slate-50 p-4 text-sm text-slate-500">
      {label}
    </p>
  );
}

function EvidenceAccordion({ data }: { data: ExtractedContent }) {
  const [open, setOpen] = useState(false);
  const candidates = [
    ...Object.values(data.respostas_acompanhamento || {}).flatMap((item) =>
      item.evidencias.map((evidence) => ({
        fonte: evidence.fonte,
        campo: evidence.campo,
        descricao: evidence.trecho,
        url: evidence.url,
        rotulo: evidence.rotulo,
      })),
    ),
    ...(data.evidencias || []),
  ];
  const seen = new Set<string>();
  const evidences = candidates.filter((item) => {
    const key = `${item.fonte}|${item.campo}|${item.descricao}`;
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
  return (
    <div className="overflow-hidden rounded-xl border border-slate-200 bg-slate-50">
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        className="flex w-full items-center justify-between gap-4 px-5 py-4 text-left"
      >
        <div>
          <div className="font-medium text-slate-900">
            Fontes, evidências e limitações
          </div>
          <div className="mt-1 text-xs text-slate-500">
            Apêndice técnico da análise
          </div>
        </div>
        <ChevronDown
          size={18}
          className={`transition-transform ${open ? "rotate-180" : ""}`}
        />
      </button>
      {open && (
        <div className="border-t border-slate-200 bg-white px-5 py-5 animate-card-in">
          <div className="grid gap-6 lg:grid-cols-2">
            <div>
              <div className="text-xs font-medium uppercase tracking-[0.08em] text-slate-400">
                Fontes utilizadas
              </div>
              <TagList
                items={data.redes_analisadas}
                empty="Nenhuma fonte válida identificada."
              />
            </div>
            <div>
              <div className="text-xs font-medium uppercase tracking-[0.08em] text-slate-400">
                Limitações
              </div>
              <div className="mt-3">
                <BulletList
                  items={data.limitacoes}
                  empty="Nenhuma limitação relevante registrada."
                />
              </div>
            </div>
          </div>
          <div className="mt-6 overflow-x-auto rounded-xl border border-slate-200">
            <div className="grid min-w-[720px] grid-cols-[160px_180px_1fr] border-b border-slate-200 bg-slate-50 px-4 py-3 text-[10px] font-medium uppercase tracking-[0.08em] text-slate-400">
              <span>Fonte</span>
              <span>Campo</span>
              <span>Evidência</span>
            </div>
            {evidences.length ? (
              evidences.map((item, index) => (
                <div
                  key={index}
                  className="grid min-w-[720px] grid-cols-[160px_180px_1fr] border-b border-slate-100 px-4 py-3 text-sm last:border-b-0"
                >
                  <span className="font-medium text-slate-700">
                    {text(item.fonte, "Fonte pública")}
                  </span>
                  <span className="text-slate-500">
                    {item.fonte === "Google" && item.url?.startsWith("https://") ? (
                      <a
                        href={item.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="break-words text-blue-700 underline"
                      >
                        {text(item.rotulo, "Abrir fonte")}
                      </a>
                    ) : text(item.campo, "—")}
                  </span>
                  <span className="leading-6 text-slate-600">
                    {text(item.descricao, "—")}
                  </span>
                </div>
              ))
            ) : (
              <div className="p-4 text-sm text-slate-500">
                Nenhuma evidência detalhada foi registrada.
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
