// ==========================================================================
// Configuração Inicial e Elementos do DOM
// ==========================================================================
const studentForm = document.getElementById('studentForm');
const submitBtn = document.getElementById('submitBtn');
const clearBtn = document.getElementById('clearBtn');
const saveBtn = document.getElementById('saveBtn');
const saveStatus = document.getElementById('saveStatus'); // Opcional no novo HTML, mas mantido por compatibilidade
const statusRunning = document.getElementById('statusRunning');
const statusProgress = document.getElementById('statusProgress');
const errorContainer = document.getElementById('errorContainer');
const errorContent = document.getElementById('errorContent');
const analysisContainer = document.getElementById('analysisContainer');
const dataCardsContainer = document.getElementById('dataCardsContainer');
const studentInfoBox = document.getElementById('studentInfoBox');

// Variável para polling
let pollingInterval = null;

// ==========================================================================
// Lógica de Navegação das Abas (Tabs)
// ==========================================================================
const tabs = ['Analise', 'Alunos', 'Relatorio'];

tabs.forEach(tab => {
    const btn = document.getElementById(`tab${tab}`);
    if (btn) {
        btn.addEventListener('click', () => switchTab(tab));
    }
});

function switchTab(activeTab) {
    tabs.forEach(tab => {
        const btn = document.getElementById(`tab${tab}`);
        const content = document.getElementById(`ab${tab}`);

        if (btn && content) {
            // Remove estados ativos
            btn.classList.remove('active', 'text-slate-700');
            btn.classList.add('text-slate-500', 'border-transparent');
            content.classList.add('hidden');
        }
    });

    const activeBtn = document.getElementById(`tab${activeTab}`);
    const activeContent = document.getElementById(`ab${activeTab}`);

    if (activeBtn && activeContent) {
        // Adiciona estados ativos
        activeBtn.classList.add('active');
        activeBtn.classList.remove('text-slate-500', 'border-transparent');
        activeContent.classList.remove('hidden');
    }
}

function toggleNetworkVisual(item, checkbox) {
    const urlInput = item.querySelector('.network-url');
    if (checkbox.checked) {
        item.classList.add('border-blue-400', 'bg-blue-50/30');
        if (urlInput) urlInput.classList.remove('hidden');
    } else {
        item.classList.remove('border-blue-400', 'bg-blue-50/30');
        if (urlInput) urlInput.classList.add('hidden');
    }
}

function setupNetworkEvents() {
    document.querySelectorAll('.network-item').forEach(item => {
        item.onclick = null; // Previne duplicidade de eventos
        item.onclick = (e) => {
            // Ignora o clique se o usuário estiver focando em um input de texto/url
            if (e.target.tagName === 'INPUT' && (e.target.type === 'url' || e.target.type === 'text')) return;

            const checkbox = item.querySelector('.network-check');
            
            // Se o usuário não clicou DIRETAMENTE no checkbox, nós invertemos o valor via JS
            if (e.target !== checkbox) {
                checkbox.checked = !checkbox.checked;
            }
            
            // Aplica os estilos visuais
            toggleNetworkVisual(item, checkbox);
        };
    });
}

// Inicializa os eventos da rede
setupNetworkEvents();

// Lógica de Adicionar Redes
const addNetworkBtn = document.getElementById('addNetworkBtn');

if (addNetworkBtn) {
    addNetworkBtn.addEventListener('click', () => {
        const container = document.getElementById('networksContainer');
        const id = Date.now();

        const div = document.createElement('div');
        div.className = 'network-item group p-3 border border-slate-200 rounded-lg hover:border-blue-300 transition-colors cursor-pointer';

        div.innerHTML = `
            <label class="flex items-center gap-3 cursor-pointer mb-2 pointer-events-none">
                <input type="checkbox" value="custom_${id}" class="network-check w-4 h-4 text-blue-600 rounded pointer-events-none">
                <input type="text" placeholder="Nome da rede..." class="text-sm border-b border-slate-300 outline-none bg-transparent pointer-events-auto">
            </label>
            <input type="url" data-network="custom_${id}" 
                class="network-url w-full text-xs p-2 bg-slate-50 border border-slate-200 rounded hidden pointer-events-auto" 
                placeholder="URL do perfil...">
        `;

        container.appendChild(div);
        setupNetworkEvents(); // Reaplica os eventos para o novo elemento
    });
}

// Criar cards de dados estruturados com ícones Lucide
//
// Layout dividido em 2 blocos para evitar "buracos" visuais:
// 1) quick-facts-grid -> dados curtos (nome, cargo, empresa...), em linha, altura natural
// 2) detail-cards-grid -> textos longos (formação, resumo, impacto...), em colunas
//    estilo masonry, onde cada card tem só a altura que o próprio conteúdo precisa
function createDataCards(data) {
    if (!data || typeof data !== 'object') return '';

    let quickFactsHtml = '';
    let detailHtml = '';

    // Card curto e compacto (uma linha de contexto, ex: Cargo, Empresa, Localização)
    const buildQuickFact = (cssClass, icon, label, value) => {
        return `
        <div class="quick-fact ${cssClass}">
            <div class="qf-icon"><i data-lucide="${icon}" class="w-3.5 h-3.5"></i></div>
            <div class="min-w-0">
                <p class="qf-label">${label}</p>
                <p class="qf-value">${value}</p>
            </div>
        </div>`;
    };

    // Card de análise, com altura livre (texto longo, listas, parágrafos)
    const buildDetailCard = (cssClass, icon, title, content) => {
        return `
        <div class="data-card ${cssClass}">
            <h4 class="flex items-center gap-2">
                <i data-lucide="${icon}" class="w-4 h-4"></i> ${title}
            </h4>
            <div class="mt-2">${content}</div>
        </div>`;
    };

    // Lista de itens em formato de badge/tag (skills, certificações, redes)
    const buildTags = (items, tagClass = 'bg-slate-100 text-slate-700 border-slate-200') => {
        return `<div class="flex flex-wrap gap-1.5 mt-1">${items.map(i =>
            `<span class="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium border ${tagClass}">${i}</span>`
        ).join('')}</div>`;
    };

    // ===================== QUICK FACTS (dados objetivos e curtos) =====================
    if (data.nome || data.name) {
        const name = String(data.nome || data.name).trim();
        if (name) quickFactsHtml += buildQuickFact('career', 'user', 'Nome', name);
    }

    if (data.cargo || data.current_position || data.position) {
        const position = String(data.cargo || data.current_position || data.position).trim();
        if (position) quickFactsHtml += buildQuickFact('career', 'briefcase', 'Cargo Atual', position);
    }

    if (data.empresa || data.company || data.current_company) {
        const company = String(data.empresa || data.company || data.current_company).trim();
        if (company) quickFactsHtml += buildQuickFact('career', 'building', 'Empresa', company);
    }

    if (data.área || data.area || data.field) {
        const field = String(data.área || data.area || data.field).trim();
        if (field) quickFactsHtml += buildQuickFact('career', 'target', 'Área de Atuação', field);
    }

    if (data.localização || data.location || data.city) {
        const location = String(data.localização || data.location || data.city).trim();
        if (location) quickFactsHtml += buildQuickFact('location', 'map-pin', 'Localização', location);
    }

    if (data.nivel_carreira) {
        quickFactsHtml += buildQuickFact('career', 'trending-up', 'Nível', data.nivel_carreira);
    }

    if (data.tempo_insercao_meses !== undefined && data.tempo_insercao_meses !== null) {
        quickFactsHtml += buildQuickFact('impact', 'clock', 'Time-to-Hire', `${data.tempo_insercao_meses} meses`);
    }

    if (data.regime_trabalho) {
        quickFactsHtml += buildQuickFact('info', 'monitor', 'Regime', data.regime_trabalho);
    }

    // ===================== DETAIL CARDS (textos longos / listas) =====================
    if (data.formação || data.education || data.degree) {
        const education = String(data.formação || data.education || data.degree).trim();
        if (education) detailHtml += buildDetailCard('education', 'graduation-cap', 'Formação', `<p>${education}</p>`);
    }

    if (data.histórico && Array.isArray(data.histórico) && data.histórico.length > 0) {
        const exp = data.histórico.map(item => {
            if (typeof item === 'string') return String(item).trim();
            if (typeof item === 'object' && item.descrição) return String(item.descrição).trim();
            if (typeof item === 'object' && item.description) return String(item.description).trim();
            return '';
        }).filter(x => x);
        if (exp.length > 0) detailHtml += buildDetailCard('career', 'history', 'Histórico Profissional', `<p>${exp.join(', ')}</p>`);
    }

    if (data.certificações && Array.isArray(data.certificações) && data.certificações.length > 0) {
        const certs = data.certificações.map(cert => {
            if (typeof cert === 'string') return String(cert).trim();
            if (typeof cert === 'object' && cert.descrição) return String(cert.descrição).trim();
            if (typeof cert === 'object' && cert.nome) return String(cert.nome).trim();
            return '';
        }).filter(x => x);
        if (certs.length > 0) detailHtml += buildDetailCard('education', 'award', 'Certificações', buildTags(certs, 'bg-emerald-50 text-emerald-700 border-emerald-200'));
    }

    if (data.impacto) {
        const impact = String(data.impacto).trim();
        if (impact) detailHtml += buildDetailCard('impact', 'star', 'Impacto da Graduação', `<p>${impact}</p>`);
    }

    if (data.resumo) {
        const summary = String(data.resumo).trim();
        if (summary) detailHtml += buildDetailCard('summary', 'bar-chart-2', 'Resumo Executivo', `<p>${summary}</p>`);
    }

    if (data.conclusões) {
        const conclusions = String(data.conclusões).trim();
        if (conclusions) detailHtml += buildDetailCard('conclusions', 'check-circle', 'Conclusões', `<p>${conclusions}</p>`);
    }

    if (data.redes_analisadas && Array.isArray(data.redes_analisadas) && data.redes_analisadas.length > 0) {
        const networks = data.redes_analisadas.filter(n => String(n).trim());
        if (networks.length > 0) detailHtml += buildDetailCard('info', 'link', 'Redes Analisadas', buildTags(networks, 'bg-slate-100 text-slate-700 border-slate-200'));
    }

    if (data.skills_detectadas && data.skills_detectadas.length > 0) {
        detailHtml += buildDetailCard('info', 'wrench', 'Skills', buildTags(data.skills_detectadas, 'bg-blue-50 text-blue-700 border-blue-200'));
    }

    if (data.skills_gap && data.skills_gap.length > 0) {
        detailHtml += buildDetailCard('impact', 'alert-triangle', 'Gap Tecnológico', buildTags(data.skills_gap, 'bg-amber-50 text-amber-700 border-amber-200'));
    }

    if (!quickFactsHtml && !detailHtml) return '';

    let html = '';
    if (quickFactsHtml) html += `<div class="quick-facts-grid">${quickFactsHtml}</div>`;
    if (detailHtml) html += `<div class="detail-cards-grid">${detailHtml}</div>`;

    return html;
}

function displayStudentInfo(name, course, year) {
    document.getElementById('studentNameDisplay').textContent = name;
    document.getElementById('courseDisplay').textContent = course ? `${course}` : 'Curso não informado';
    document.getElementById('yearDisplay').textContent = year ? `| Graduado em ${year}` : '';
    studentInfoBox.classList.remove('hidden');
}

function updateStatusDisplay(status) {
    // Status badges com Tailwind
    if (status.running) {
        statusRunning.textContent = 'Processando...';
        statusRunning.className = 'text-sm font-bold px-3 py-1 bg-amber-100 text-amber-700 rounded-full flex items-center gap-2';
        statusRunning.innerHTML = `<i data-lucide="loader-2" class="w-3 h-3 animate-spin"></i> Processando...`;
    } else if (status.error) {
        statusRunning.textContent = 'Falha na análise';
        statusRunning.className = 'text-sm font-bold px-3 py-1 bg-red-100 text-red-700 rounded-full flex items-center gap-2';
        statusRunning.innerHTML = `<i data-lucide="alert-circle" class="w-3 h-3"></i> Falha`;
    } else if (status.extracted_content) {
        statusRunning.textContent = 'Análise concluída';
        statusRunning.className = 'text-sm font-bold px-3 py-1 bg-emerald-100 text-emerald-700 rounded-full flex items-center gap-2';
        statusRunning.innerHTML = `<i data-lucide="check-circle-2" class="w-3 h-3"></i> Concluído`;
    } else {
        statusRunning.textContent = 'Aguardando';
        statusRunning.className = 'text-sm font-bold px-3 py-1 bg-slate-100 text-slate-500 rounded-full italic';
    }

    statusProgress.textContent = status.progress || '-';

    // Conteúdo Extraído
    if (status.extracted_content && typeof status.extracted_content === 'object') {
        try {
            const dataCardsHtml = createDataCards(status.extracted_content);
            if (dataCardsHtml) {
                // Verifica se o container acabou de ser exibido (transição de hidden para visível)
                const wasHidden = analysisContainer.classList.contains('hidden');
                
                dataCardsContainer.innerHTML = dataCardsHtml;
                analysisContainer.classList.remove('hidden');

                // scroll suave pra mostrar resultado apenas na primeira renderização
                if (wasHidden) {
                    setTimeout(() => {
                        analysisContainer.scrollIntoView({
                            behavior: 'smooth',
                            block: 'start'
                        });
                    }, 200);
                }

                if (saveBtn) saveBtn.classList.remove('hidden');

                // Recarrega os ícones nos novos elementos criados
                if (window.lucide) lucide.createIcons();
            }
        } catch (e) {
            console.error('Erro ao processar conteúdo extraído:', e);
            analysisContainer.classList.add('hidden');
        }
    } else {
        analysisContainer.classList.add('hidden');
        if (saveBtn) saveBtn.classList.add('hidden');
    }

    // Erros
    if (status.error) {
        errorContent.textContent = status.error;
        errorContainer.classList.remove('hidden');
    } else {
        errorContainer.classList.add('hidden');
    }

    // Atualiza ícones gerais do status
    if (window.lucide) lucide.createIcons();
}

// ==========================================================================
// Lógica de Comunicação com a API
// ==========================================================================

function setButtonLoadingState(isLoading) {
    const defaultContent = `<i data-lucide="play" class="w-4 h-4"></i> Iniciar Monitoramento`;
    const loadingContent = `<i data-lucide="loader-2" class="w-5 h-5 animate-spin"></i> Processando IA...`;

    if (isLoading) {
        submitBtn.disabled = true;
        submitBtn.innerHTML = loadingContent;
        submitBtn.classList.add('opacity-75', 'cursor-not-allowed');
    } else {
        submitBtn.disabled = false;
        submitBtn.innerHTML = defaultContent;
        submitBtn.classList.remove('opacity-75', 'cursor-not-allowed');
    }
    if (window.lucide) lucide.createIcons();
}

async function handleStudentSubmit(e) {
    e.preventDefault();

    const studentName = document.getElementById('studentName').value;
    const studentEmail = document.getElementById('studentEmail').value;
    const graduationYear = document.getElementById('graduationYear').value;
    const course = document.getElementById('course').value;

    const socialNetworks = [];
    const networkUrls = {};

    document.querySelectorAll('.network-check:checked').forEach(checkbox => {
        const network = checkbox.value;
        socialNetworks.push(network);
        const url = document.querySelector(`input[data-network="${network}"][type="url"]`)?.value;
        if (url) networkUrls[network] = url;
    });

    if (!studentName || socialNetworks.length === 0) {
        alert('Por favor, preencha o nome do aluno e selecione pelo menos uma rede social');
        return;
    }

    setButtonLoadingState(true);

    try {
        const response = await fetch('/api/execute', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                student_name: studentName,
                student_email: studentEmail,
                graduation_year: graduationYear,
                course: course,
                social_networks: socialNetworks,
                network_urls: networkUrls
            })
        });

        if (!response.ok) {
            const error = await response.json();
            alert('Erro: ' + error.error);
            setButtonLoadingState(false);
            return;
        }

        displayStudentInfo(studentName, course, graduationYear);
        startStatusPolling();

    } catch (error) {
        console.error('Erro:', error);
        alert('Erro ao enviar análise. Verifique a conexão do backend.');
        setButtonLoadingState(false);
    }
}

function startStatusPolling() {
    pollingInterval = setInterval(checkStatus, 1000);
}

async function checkStatus() {
    try {
        const response = await fetch('/api/status');
        const status = await response.json();

        updateStatusDisplay(status);

        if (!status.running) {
            clearInterval(pollingInterval);
            pollingInterval = null;
            setButtonLoadingState(false);
        }
    } catch (error) {
        console.error('Erro ao verificar status:', error);
    }
}

async function handleSaveStudent() {
    try {
        const originalBtnHtml = saveBtn.innerHTML;
        saveBtn.disabled = true;
        saveBtn.innerHTML = `<i data-lucide="loader-2" class="w-4 h-4 animate-spin inline"></i> Salvando...`;
        if (window.lucide) lucide.createIcons();

        // Coleta dados novamente
        const studentName = document.getElementById('studentName').value;
        const studentEmail = document.getElementById('studentEmail').value;
        const graduationYear = document.getElementById('graduationYear').value;
        const course = document.getElementById('course').value;

        const selectedNetworks = [];
        const networkUrls = {};
        document.querySelectorAll('.network-check:checked').forEach(checkbox => {
            const network = checkbox.value;
            selectedNetworks.push(network);
            const url = document.querySelector(`input[data-network="${network}"][type="url"]`)?.value;
            if (url) networkUrls[network] = url;
        });

        const response = await fetch('/api/status');
        const status = await response.json();

        if (!status.extracted_content) {
            alert('Nenhuma informação para salvar. Execute a análise primeiro.');
            saveBtn.disabled = false;
            saveBtn.innerHTML = originalBtnHtml;
            return;
        }

        const saveData = {
            student_name: studentName || 'Sem Nome',
            student_email: studentEmail,
            graduation_year: graduationYear,
            course: course,
            networks: selectedNetworks,
            network_urls: networkUrls,
            extracted_content: status.extracted_content
        };

        const saveResponse = await fetch('/api/save', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(saveData)
        });

        const saveResult = await saveResponse.json();

        if (saveResult.success) {
            saveBtn.innerHTML = `<i data-lucide="check" class="w-4 h-4 inline"></i> Salvo com Sucesso!`;
            saveBtn.classList.replace('bg-emerald-600', 'bg-slate-800');
            saveBtn.classList.replace('hover:bg-emerald-700', 'hover:bg-slate-900');
            if (window.lucide) lucide.createIcons();

            setTimeout(() => {
                saveBtn.disabled = false;
                saveBtn.innerHTML = originalBtnHtml;
                saveBtn.classList.replace('bg-slate-800', 'bg-emerald-600');
                saveBtn.classList.replace('hover:bg-slate-900', 'hover:bg-emerald-700');
                if (window.lucide) lucide.createIcons();
            }, 3000);
        } else {
            alert(`Erro: ${saveResult.message}`);
            saveBtn.disabled = false;
            saveBtn.innerHTML = originalBtnHtml;
        }
    } catch (error) {
        console.error('Erro ao salvar:', error);
        alert('Erro de conexão ao salvar os dados.');
        saveBtn.disabled = false;
        saveBtn.innerHTML = 'Tentar Novamente';
    }
}

async function handleClear() {
    try {
        await fetch('/api/clear', { method: 'POST' });

        studentForm.reset();

        // Esconde URLs extras
        document.querySelectorAll('.network-url').forEach(el => el.classList.add('hidden'));
        document.querySelectorAll('.network-item').forEach(el => el.classList.remove('border-blue-400', 'bg-blue-50/30'));

        statusRunning.textContent = 'Aguardando';
        statusRunning.className = 'text-sm font-bold px-3 py-1 bg-slate-100 text-slate-500 rounded-full italic';
        statusProgress.textContent = '-';

        analysisContainer.classList.add('hidden');
        errorContainer.classList.add('hidden');
        studentInfoBox.classList.add('hidden');
        dataCardsContainer.innerHTML = '';

        if (pollingInterval) {
            clearInterval(pollingInterval);
            pollingInterval = null;
        }

        setButtonLoadingState(false);

    } catch (error) {
        console.error('Erro ao limpar:', error);
    }
}

// Inicializa checando o status
window.addEventListener('load', checkStatus);

// ==========================================================================
// Event Listeners Principais (Conectando os botões às funções)
// ==========================================================================

// Conecta o formulário à função de iniciar o agente
if (studentForm) {
    studentForm.addEventListener('submit', handleStudentSubmit);
}

// Conecta o botão de salvar à função de salvar
if (saveBtn) {
    saveBtn.addEventListener('click', handleSaveStudent);
}

// Conecta o botão de descartar/limpar à função de limpar
if (clearBtn) {
    clearBtn.addEventListener('click', handleClear);
}