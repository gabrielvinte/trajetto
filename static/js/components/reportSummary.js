import { statCard } from './statCard.js';

export function reportSummary(report) {
    return `
        <div class="grid grid-4">
            ${statCard({ label: 'Egressos analisados', value: report.total_egressos || 0, note: 'Base salva no sistema' })}
            ${statCard({ label: 'Inserção profissional', value: `${report.percentual_insercao || 0}%`, note: `${report.inseridos_mercado || 0} com evidência de atuação` })}
            ${statCard({ label: 'Impacto médio', value: `${report.impacto_medio || 0}/100`, note: 'Score ponderado institucional' })}
            ${statCard({ label: 'Confiança média', value: `${report.confianca_media || 0}/100`, note: 'Robustez dos dados públicos' })}
        </div>
        <div class="card">
            <div class="card-header">
                <div><h3 class="card-title">Resumo executivo</h3></div>
            </div>
            <p style="color:var(--muted); line-height:1.7; margin:0">${report.resumo_executivo || ''}</p>
        </div>
        <div class="card">
            <div class="card-header">
                <div><h3 class="card-title">Insights acionáveis</h3></div>
            </div>
            <ul class="insight-list">${(report.insights || []).map(i => `<li>${i}</li>`).join('')}</ul>
        </div>
    `;
}
