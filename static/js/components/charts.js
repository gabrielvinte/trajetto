const charts = new Map();

function destroy(id) {
    if (charts.has(id)) {
        charts.get(id).destroy();
        charts.delete(id);
    }
}

function baseOptions() {
    return {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { position: 'bottom' } },
    };
}

export function renderDoughnut(id, labels, values) {
    const ctx = document.getElementById(id);
    if (!ctx) return;
    destroy(id);
    charts.set(id, new Chart(ctx, {
        type: 'doughnut',
        data: { labels, datasets: [{ data: values, borderWidth: 2 }] },
        options: { ...baseOptions(), cutout: '62%' },
    }));
}

export function renderBar(id, labels, values, horizontal = false) {
    const ctx = document.getElementById(id);
    if (!ctx) return;
    destroy(id);
    charts.set(id, new Chart(ctx, {
        type: 'bar',
        data: { labels, datasets: [{ data: values, borderWidth: 1, borderRadius: 8 }] },
        options: { ...baseOptions(), indexAxis: horizontal ? 'y' : 'x', plugins: { legend: { display: false } }, scales: { x: { beginAtZero: true }, y: { beginAtZero: true } } },
    }));
}

export function renderLine(id, labels, values) {
    const ctx = document.getElementById(id);
    if (!ctx) return;
    destroy(id);
    charts.set(id, new Chart(ctx, {
        type: 'line',
        data: { labels, datasets: [{ data: values, tension: .35, fill: false }] },
        options: { ...baseOptions(), plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true } } },
    }));
}
