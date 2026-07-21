import { formatScore } from '../utils/formatters.js';

const LABELS = {
    insercao_profissional: 'Inserção profissional',
    aderencia_formacao: 'Aderência à formação',
    progressao_trajetoria: 'Progressão de trajetória',
    aplicacao_pratica: 'Aplicação prática',
    robustez_evidencias: 'Robustez das evidências',
};

export function scoreBar(label, value) {
    const score = Math.max(0, Math.min(Number(value || 0), 100));
    return `
        <div class="score-row">
            <div class="score-label"><span>${label}</span><strong>${formatScore(score)}/100</strong></div>
            <div class="score-bar"><div class="score-fill" style="width:${score}%"></div></div>
        </div>
    `;
}

export function impactScoreCard(data) {
    const dimensions = data?.dimensoes_impacto || {};
    const rows = Object.entries(LABELS).map(([key, label]) => scoreBar(label, dimensions[key] || 0)).join('');
    return `
        <div class="data-card impact">
            <h4>Impacto da graduação</h4>
            <div class="score-block">
                ${scoreBar('Score final', data?.score_impacto || 0)}
                ${rows}
            </div>
        </div>
    `;
}
