export function statCard({ label, value, note = '' }) {
    return `
        <article class="card stat-card">
            <div>
                <div class="stat-label">${label}</div>
                <div class="stat-value">${value}</div>
            </div>
            ${note ? `<div class="stat-note">${note}</div>` : ''}
        </article>
    `;
}
