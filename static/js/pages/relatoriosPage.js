import { relatorioApi } from '../api/relatorioApi.js';
import { reportSummary } from '../components/reportSummary.js';
import { renderReportCharts } from '../components/reportCharts.js';
import { alunoTable } from '../components/alunoTable.js';
import { refreshIcons } from '../utils/dom.js';

export async function renderRelatoriosPage(root) {
    root.innerHTML = '<div class="loading"><i data-lucide="loader-2" class="spin"></i> Gerando relatório...</div>';
    refreshIcons();
    const report = await relatorioApi.relatorio();
    root.innerHTML = `
        <div class="report-layout">
            ${reportSummary(report)}
            <div class="grid grid-2">
                <section class="card"><div class="card-header"><div><h3 class="card-title">Distribuição por impacto</h3></div></div><div class="chart-box"><canvas id="chartImpacto"></canvas></div></section>
                <section class="card"><div class="card-header"><div><h3 class="card-title">Áreas de atuação</h3></div></div><div class="chart-box"><canvas id="chartAreas"></canvas></div></section>
                <section class="card"><div class="card-header"><div><h3 class="card-title">Tecnologias recorrentes</h3></div></div><div class="chart-box"><canvas id="chartTechs"></canvas></div></section>
                <section class="card"><div class="card-header"><div><h3 class="card-title">Egressos por ano</h3></div></div><div class="chart-box"><canvas id="chartYears"></canvas></div></section>
            </div>
            <section class="card">
                <div class="card-header"><div><h3 class="card-title">Registros analisados</h3></div></div>
                ${alunoTable((report.tabela || []).map(row => ({ id: row.id, student_name: row.nome, course: row.curso, graduation_year: row.ano_formacao, updated_at: row.atualizado_em, extracted_content: { cargo_atual: row.cargo, empresa_atual: row.empresa, area_atuacao: row.area, score_impacto: row.impacto, nivel_impacto: row.nivel_impacto, score_confianca: row.confianca, nivel_confianca: row.nivel_confianca } })))}
            </section>
        </div>
    `;
    renderReportCharts(report);
    refreshIcons();
}
