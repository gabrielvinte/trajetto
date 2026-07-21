import { renderBar, renderDoughnut, renderLine } from './charts.js';

export function renderReportCharts(report) {
    const impacto = report.impacto_niveis || [];
    renderDoughnut('chartImpacto', impacto.map(i => i.nivel), impacto.map(i => i.count));

    const areas = (report.areas || []).slice(0, 8);
    renderBar('chartAreas', areas.map(a => a.area), areas.map(a => a.count), true);

    const techs = (report.tecnologias || []).slice(0, 10);
    renderBar('chartTechs', techs.map(t => t.tecnologia), techs.map(t => t.count), true);

    const years = (report.anos || []).filter(a => a.ano !== 'Não informado');
    renderLine('chartYears', years.map(a => a.ano), years.map(a => a.count));
}
