// Variáveis para controlar gráficos
let charts = {};

// Setup das abas
const tabAnaliseBtn = document.getElementById('tabAnalise');
const tabAlunosBtn = document.getElementById('tabAlunos');
const tabRelatorioBtn = document.getElementById('tabRelatorio');
const abAnalise = document.getElementById('abAnalise');
const abAlunos = document.getElementById('abAlunos');
const abRelatorio = document.getElementById('abRelatorio');

// Event listeners das abas
if (tabAnaliseBtn) {
    tabAnaliseBtn.addEventListener('click', () => showTab('analise'));
}
if (tabAlunosBtn) {
    tabAlunosBtn.addEventListener('click', () => {
        showTab('alunos');
        if (typeof loadAlunos === 'function') loadAlunos();
    });
}
if (tabRelatorioBtn) {
    tabRelatorioBtn.addEventListener('click', () => {
        showTab('relatorio');
        loadRelatorio();
    });
}

// Função para mostrar aba
function showTab(tab) {
    const tabButtons = document.querySelectorAll('.tab-btn');

    // Remove classe active de todos os botões
    tabButtons.forEach(btn => btn.classList.remove('active'));

    // Esconde todas as abas
    if (abAnalise) abAnalise.classList.add('hidden');
    if (abAlunos) abAlunos.classList.add('hidden');
    if (abRelatorio) abRelatorio.classList.add('hidden');

    // Mostra aba selecionada e ativa botão
    if (tab === 'analise') {
        if (abAnalise) abAnalise.classList.remove('hidden');
        if (tabAnaliseBtn) tabAnaliseBtn.classList.add('active');
    } else if (tab === 'alunos') {
        if (abAlunos) abAlunos.classList.remove('hidden');
        if (tabAlunosBtn) tabAlunosBtn.classList.add('active');
    } else {
        if (abRelatorio) abRelatorio.classList.remove('hidden');
        if (tabRelatorioBtn) tabRelatorioBtn.classList.add('active');
    }
}

// Função para carregar e exibir relatório
async function loadRelatorio() {
    try {
        console.log('📊 Carregando relatório...');

        const response = await fetch('/api/relatorio');
        const data = await response.json();

        if (!data.success) {
            console.error('Erro ao carregar relatório:', data.message);
            return;
        }

        // Atualiza métricas
        document.getElementById('metricTotalAlunos').textContent = data.total_alunos;
        document.getElementById('metricMercado').textContent = data.mercado_trabalho;
        document.getElementById('metricMercadoPercent').textContent = `${data.mercado_percent}%`;
        document.getElementById('metricImpacto').textContent = data.com_impacto;
        document.getElementById('metricImpactoPercent').textContent = `${data.impacto_percent}%`;
        document.getElementById('metricAreas').textContent = data.total_areas;

        // Renderiza gráficos
        renderChartAreas(data.areas);
        renderChartStatus(data.status);
        renderChartEmpresas(data.empresas);

        console.log('✅ Relatório carregado com sucesso');
    } catch (error) {
        console.error('❌ Erro ao carregar relatório:', error);
    }
}

// Gráfico de Áreas
function renderChartAreas(areas) {
    const ctx = document.getElementById('chartAreas');
    if (!ctx) return;

    // Destruir gráfico anterior
    if (charts.areas) {
        charts.areas.destroy();
    }

    const labels = areas.map(a => a.area.substring(0, 30));
    const data = areas.map(a => a.count);
    const colors = [
        '#3B82F6', '#10B981', '#F59E0B', '#EF4444', '#8B5CF6',
        '#EC4899', '#14B8A6', '#F97316', '#6366F1', '#06B6D4'
    ];

    charts.areas = new Chart(ctx, {
        type: 'doughnut',
        data: {
            labels: labels,
            datasets: [{
                data: data,
                backgroundColor: colors.slice(0, labels.length),
                borderColor: '#fff',
                borderWidth: 2
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: true,
            plugins: {
                legend: {
                    position: 'bottom',
                    labels: {
                        font: { size: 12 },
                        padding: 15
                    }
                }
            }
        }
    });
}

// Gráfico de Status
function renderChartStatus(status) {
    const ctx = document.getElementById('chartStatus');
    if (!ctx) return;

    // Destruir gráfico anterior
    if (charts.status) {
        charts.status.destroy();
    }

    const labels = status.map(s => s.status);
    const data = status.map(s => s.count);

    charts.status = new Chart(ctx, {
        type: 'pie',
        data: {
            labels: labels,
            datasets: [{
                data: data,
                backgroundColor: ['#10B981', '#E5E7EB'],
                borderColor: '#fff',
                borderWidth: 2
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: true,
            plugins: {
                legend: {
                    position: 'bottom',
                    labels: {
                        font: { size: 12 },
                        padding: 15
                    }
                }
            }
        }
    });
}

// Gráfico de Empresas
function renderChartEmpresas(empresas) {
    const ctx = document.getElementById('chartEmpresas');
    if (!ctx) return;

    // Destruir gráfico anterior
    if (charts.empresas) {
        charts.empresas.destroy();
    }

    const labels = empresas.map(e => e.empresa.substring(0, 25));
    const data = empresas.map(e => e.count);

    charts.empresas = new Chart(ctx, {
        type: 'bar',
        data: {
            labels: labels,
            datasets: [{
                label: 'Quantidade de Profissionais',
                data: data,
                backgroundColor: '#3B82F6',
                borderColor: '#1E40AF',
                borderWidth: 1,
                borderRadius: 5
            }]
        },
        options: {
            indexAxis: 'y',
            responsive: true,
            maintainAspectRatio: true,
            plugins: {
                legend: {
                    display: true,
                    labels: { font: { size: 12 } }
                }
            },
            scales: {
                x: {
                    beginAtZero: true,
                    ticks: { stepSize: 1 }
                }
            }
        }
    });
}

// Event listener para recarregar relatório
const btnRecarregarRelatorio = document.getElementById('btnRecarregarRelatorio');
if (btnRecarregarRelatorio) {
    btnRecarregarRelatorio.addEventListener('click', () => {
        console.log('🔄 Recarregando relatório...');
        loadRelatorio();
    });
}

// Exportar funções para uso global
window.showTab = showTab;
window.loadRelatorio = loadRelatorio;
