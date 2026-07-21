export function metricCard({ title, value, description = '', status = '' }) {
    return `
        <div class="card">
            <div class="card-header">
                <div>
                    <h3 class="card-title">${title}</h3>
                    ${description ? `<p class="card-description">${description}</p>` : ''}
                </div>
                ${status ? `<span class="badge ${status.className || ''}">${status.label}</span>` : ''}
            </div>
            <div class="stat-value">${value}</div>
        </div>
    `;
}
