// Variáveis para controlar gráficos
let charts = {};

// Event listeners das abas para disparar o carregamento de dados
const tabAlunosBtnData = document.getElementById('tabAlunos');
const tabRelatorioBtnData = document.getElementById('tabRelatorio');

if (tabAlunosBtnData) {
    tabAlunosBtnData.addEventListener('click', () => {
        if (typeof loadAlunos === 'function') loadAlunos();
    });
}
if (tabRelatorioBtnData) {
    tabRelatorioBtnData.addEventListener('click', () => {
        loadRelatorio();
    });
}

// Função global showTab (Usada pelo botão "Carregar" no card do aluno)
window.showTab = function (tabId) {
    const tabMap = { 'analise': 'Analise', 'alunos': 'Alunos', 'relatorio': 'Relatorio' };
    const capitalizedTab = tabMap[tabId];

    const tabs = ['Analise', 'Alunos', 'Relatorio'];

    tabs.forEach(t => {
        const btn = document.getElementById(`tab${t}`);
        const content = document.getElementById(`ab${t}`);

        if (btn && content) {
            btn.classList.remove('active', 'text-blue-600', 'border-blue-600', 'bg-blue-50/50', 'text-slate-700');
            btn.classList.add('text-slate-500', 'border-transparent');
            content.classList.add('hidden');
        }
    });

    const activeBtn = document.getElementById(`tab${capitalizedTab}`);
    const activeContent = document.getElementById(`ab${capitalizedTab}`);

    if (activeBtn && activeContent) {
        activeBtn.classList.remove('text-slate-500', 'border-transparent');
        activeBtn.classList.add('active', 'text-blue-600', 'border-blue-600', 'bg-blue-50/50');
        activeContent.classList.remove('hidden');
    }
};

async function loadRelatorio() {
    try {
        const response = await fetch('/api/relatorio');
        const data = await response.json();

        if (!data.success) {
            console.error('Erro ao carregar relatório:', data.message);
            return;
        }

        const totalAlunos = data.total_alunos || 0;

        const mercadoPercent = totalAlunos > 0
            ? ((data.mercado_trabalho / totalAlunos) * 100).toFixed(1)
            : 0;

        const comImpacto =
            (data.impacto_alto || 0) +
            (data.impacto_medio || 0);

        const impactoPercent = totalAlunos > 0
            ? ((comImpacto / totalAlunos) * 100).toFixed(1)
            : 0;

        document.getElementById('metricTotalAlunos').textContent =
            totalAlunos;

        document.getElementById('metricMercado').textContent =
            data.mercado_trabalho || 0;

        document.getElementById('metricMercadoPercent').textContent =
            `${mercadoPercent}%`;

        document.getElementById('metricImpacto').textContent =
            comImpacto;

        document.getElementById('metricImpactoPercent').textContent =
            `${impactoPercent}%`;

        document.getElementById('metricAreas').textContent =
            (data.areas || []).length;

        renderChartAreas(data.areas || []);

        renderChartStatus([
            {
                status: 'Alto',
                count: data.impacto_alto || 0
            },
            {
                status: 'Médio',
                count: data.impacto_medio || 0
            },
            {
                status: 'Baixo',
                count: data.impacto_baixo || 0
            }
        ]);

        renderChartEmpresas(data.empresas || []);

    } catch (error) {
        console.error('Erro ao carregar relatório:', error);
    }
}

function renderChartAreas(areas) {
    const ctx = document.getElementById('chartAreas');
    if (!ctx) return; // ← null check ANTES de qualquer acesso

    if (charts.areas) charts.areas.destroy();
    const labels = areas.map(
        a => (a.area || 'Não informado').substring(0, 30)
    );
    const data = areas.map(a => a.count);

    const colors = [
        '#3B82F6', '#0EA5E9', '#06B6D4', '#14B8A6', '#10B981',
        '#8B5CF6', '#F59E0B', '#F97316', '#EF4444', '#64748B'
    ];

    charts.areas = new Chart(ctx, {
        type: 'doughnut',
        data: {
            labels: labels,
            datasets: [{
                data: data,
                backgroundColor: colors.slice(0, labels.length),
                borderColor: '#ffffff',
                borderWidth: 2,
                hoverOffset: 4
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { position: 'right', labels: { font: { family: 'Inter', size: 12 }, padding: 15 } }
            },
            cutout: '65%'
        }
    });
}

function renderChartStatus(status) {
    const ctx = document.getElementById('chartStatus');
    if (!ctx) return; // ← null check ANTES de qualquer acesso

    if (charts.status) charts.status.destroy();

    const labels = status.map(s => s.status);
    const data = status.map(s => s.count);

    charts.status = new Chart(ctx, {
        type: 'pie',
        data: {
            labels: labels,
            datasets: [{
                data: data,
                backgroundColor: ['#10B981', '#E2E8F0', '#94A3B8'],
                borderColor: '#ffffff',
                borderWidth: 2,
                hoverOffset: 4
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { position: 'right', labels: { font: { family: 'Inter', size: 12 }, padding: 15 } }
            }
        }
    });
}

function renderChartEmpresas(empresas) {
    const ctx = document.getElementById('chartEmpresas');
    if (!ctx) return; // ← null check ANTES de qualquer acesso

    if (charts.empresas) charts.empresas.destroy();

    const labels = empresas.map(
        e => (e.empresa || 'Não informado').substring(0, 25)
    );
    const data = empresas.map(e => e.count);

    charts.empresas = new Chart(ctx, {
        type: 'bar',
        data: {
            labels: labels,
            datasets: [{
                label: 'Profissionais',
                data: data,
                backgroundColor: '#3B82F6',
                borderColor: '#2563EB',
                borderWidth: 1,
                borderRadius: 4
            }]
        },
        options: {
            indexAxis: 'y',
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { display: false }
            },
            scales: {
                x: { beginAtZero: true, ticks: { stepSize: 1, font: { family: 'Inter' } }, grid: { color: '#F1F5F9' } },
                y: { ticks: { font: { family: 'Inter' } }, grid: { display: false } }
            }
        }
    });
}

const btnRecarregarRelatorio = document.getElementById('btnRecarregarRelatorio');
if (btnRecarregarRelatorio) {
    btnRecarregarRelatorio.addEventListener('click', () => {
        const icon = btnRecarregarRelatorio.querySelector('i');
        if (icon) icon.classList.add('animate-spin');

        loadRelatorio().then(() => {
            if (icon) setTimeout(() => icon.classList.remove('animate-spin'), 500);
        });
    });
}

window.loadRelatorio = loadRelatorio;