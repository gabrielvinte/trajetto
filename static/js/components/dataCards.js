import { escapeHTML, safeText } from '../utils/sanitize.js';
import { impactScoreCard } from './impactScoreCard.js';
import { impactBadgeClass } from '../utils/formatters.js';

function qf(label, value, type = 'career') {
    if (value === undefined || value === null || value === '') return '';
    return `<div class="quick-fact ${type}"><div class="qf-label">${label}</div><div class="qf-value">${escapeHTML(value)}</div></div>`;
}

function card(cls, title, content) {
    if (!content) return '';
    return `<article class="data-card ${cls}"><h4>${title}</h4>${content}</article>`;
}

function tags(items) {
    if (!Array.isArray(items) || !items.length) return '';
    return `<div class="tag-list">${items.map(i => `<span class="tag">${escapeHTML(i)}</span>`).join('')}</div>`;
}

function history(items) {
    if (!Array.isArray(items) || !items.length) return '';
    return `<div>${items.map(item => {
        if (typeof item === 'string') return `<p>${escapeHTML(item)}</p>`;
        return `<p><strong>${escapeHTML(item.cargo || 'Experiência')}</strong>${item.empresa ? ` — ${escapeHTML(item.empresa)}` : ''}<br><span>${escapeHTML(item.periodo || '')}</span><br>${escapeHTML(item.descricao || '')}</p>`;
    }).join('')}</div>`;
}

function evidenceCard(items) {
    if (!Array.isArray(items) || !items.length) return '';
    return `
        <details class="data-card info evidence-card">
            <summary><h4 style="margin:0">Evidências</h4><span class="badge">${items.length} evidências utilizadas</span></summary>
            <ul class="evidence-list">
                ${items.map(ev => `<li class="evidence-item"><strong>${escapeHTML(ev.fonte || 'Fonte')}</strong> • ${escapeHTML(ev.campo || 'campo')}: ${escapeHTML(ev.descricao || '')}</li>`).join('')}
            </ul>
        </details>
    `;
}

export function createDataCards(data) {
    if (!data || typeof data !== 'object') return '<div class="empty-state">Nenhum dado estruturado disponível.</div>';
    const quickFacts = [
        qf('Nome', data.nome),
        qf('Cargo atual', data.cargo_atual),
        qf('Empresa', data.empresa_atual),
        qf('Área de atuação', data.area_atuacao),
        qf('Localização', data.localizacao, 'location'),
        qf('Tempo até inserção', data.tempo_insercao_label, 'impact'),
        qf('Impacto', data.nivel_impacto, 'impact'),
        qf('Confiança', data.nivel_confianca, 'info'),
    ].join('');

    const details = [
        impactScoreCard(data),
        card('education', 'Formação', data.formacao ? `<p>${escapeHTML(data.formacao)}</p>` : ''),
        card('career', 'Histórico profissional', history(data.historico_profissional)),
        card('info', 'Tecnologias', tags(data.tecnologias)),
        card('education', 'Certificações', tags(data.certificacoes)),
        card('impact', 'Análise de impacto', data.impacto_descritivo ? `<p>${escapeHTML(data.impacto_descritivo)}</p>` : ''),
        card('summary', 'Resumo executivo', data.resumo_executivo ? `<p>${escapeHTML(data.resumo_executivo)}</p>` : ''),
        card('conclusions', 'Conclusões', data.conclusoes ? `<p>${escapeHTML(data.conclusoes)}</p>` : ''),
        card('info', 'Insights', Array.isArray(data.insights) ? `<ul>${data.insights.map(i => `<li>${escapeHTML(i)}</li>`).join('')}</ul>` : ''),
        card('info', 'Redes analisadas', tags(data.redes_analisadas)),
        evidenceCard(data.evidencias),
    ].join('');

    return `<div class="quick-facts-grid">${quickFacts}</div><div class="detail-cards-grid">${details}</div>`;
}
