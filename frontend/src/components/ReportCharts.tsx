import {
  BarElement,
  CategoryScale,
  Chart as ChartJS,
  LinearScale,
  Tooltip,
} from "chart.js";
import { Bar } from "react-chartjs-2";
import type { InstitutionalReport } from "../types/trajetto";
import { Card } from "./Card";

ChartJS.register(BarElement, CategoryScale, LinearScale, Tooltip);
const number = (value: number) => value.toLocaleString("pt-BR");

export function ReportCharts({ report }: { report: InstitutionalReport }) {
  const counts = report.employment;
  const distribution = [
    {
      label: "Atuação profissional identificada",
      value: counts?.employed || 0,
    },
    { label: "Desemprego informado", value: counts?.unemployed || 0 },
    {
      label: "Situação não identificada",
      value: counts?.unknown || 0,
    },
  ];
  const total = distribution.reduce((sum, item) => sum + item.value, 0);
  const comparisons = report.atuacao_atual_formacao || [];

  return (
    <div className="grid gap-5 xl:grid-cols-2">
      <Card className="p-5 sm:p-6">
        <h3 className="font-semibold text-slate-900">Inserção profissional</h3>
        <ul className="mt-7 space-y-7">
          {distribution.map((item) => {
            const percentage = total ? (item.value / total) * 100 : 0;
            return (
              <li key={item.label}>
                <div className="mb-2 flex items-start justify-between gap-4 text-sm">
                  <span className="text-slate-600">{item.label}</span>
                  <span className="shrink-0 tabular-nums">
                    <strong className="font-semibold text-slate-900">
                      {number(item.value)}
                    </strong>
                    <span className="ml-2 text-xs text-slate-500">
                      {percentage.toLocaleString("pt-BR", {
                        maximumFractionDigits: 1,
                      })}
                      %
                    </span>
                  </span>
                </div>
                <div
                  role="progressbar"
                  aria-label={item.label}
                  aria-valuenow={item.value}
                  aria-valuemin={0}
                  aria-valuemax={total || 1}
                  aria-valuetext={`${number(item.value)} de ${number(total)} egressos`}
                  className="h-2 overflow-hidden rounded-full bg-slate-100"
                >
                  <div
                    className="h-full rounded-full bg-blue-700"
                    style={{ width: `${percentage}%` }}
                  />
                </div>
              </li>
            );
          })}
        </ul>
      </Card>
      <Card className="p-5 sm:p-6">
        <h3 className="font-semibold text-slate-900">Atuação atual e formação recebida</h3>
        <div className="mt-5 h-[260px]">
          <Bar
            aria-label="Relação entre a atuação atual dos egressos e a formação recebida"
            role="img"
            data={{
              labels: comparisons.map((item) => item.situacao),
              datasets: [
                {
                  label: "Egressos",
                  data: comparisons.map((item) => item.count),
                  backgroundColor: "#000066",
                  borderRadius: 3,
                  barThickness: 18,
                },
              ],
            }}
            options={{
              responsive: true,
              maintainAspectRatio: false,
              indexAxis: "y",
              plugins: { legend: { display: false } },
              scales: {
                x: {
                  beginAtZero: true,
                  grid: { color: "#f1f5f9" },
                  ticks: { precision: 0, color: "#64748b" },
                },
                y: {
                  grid: { display: false },
                  ticks: {
                    color: "#475569",
                    font: { size: 11 },
                    callback: function (value) {
                      const label = this.getLabelForValue(Number(value));
                      return label.length > 27
                        ? `${label.slice(0, 25)}…`
                        : label;
                    },
                  },
                },
              },
            }}
          />
        </div>
      </Card>
    </div>
  );
}
