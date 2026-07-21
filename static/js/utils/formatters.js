export function formatPercent(value) {
    const n = Number(value || 0);
    return `${n.toFixed(n % 1 === 0 ? 0 : 1)}%`;
}

export function formatScore(value) {
    if (value === null || value === undefined || value === '') return '0';
    return String(Math.round(Number(value) || 0));
}

export function formatDate(value) {
    if (!value) return 'Não informado';
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return String(value);
    return date.toLocaleDateString('pt-BR');
}

export function impactBadgeClass(level) {
    const value = String(level || '').toLowerCase();
    if (value.includes('alto') || value.includes('relevante')) return 'success';
    if (value.includes('moderado') || value.includes('médio') || value.includes('media')) return 'warning';
    if (value.includes('baixo')) return 'danger';
    return '';
}
