// Elementos do DOM
const studentForm = document.getElementById('studentForm');
const submitBtn = document.getElementById('submitBtn');
const clearBtn = document.getElementById('clearBtn');
const saveBtn = document.getElementById('saveBtn');
const saveStatus = document.getElementById('saveStatus');
const statusRunning = document.getElementById('statusRunning');
const statusProgress = document.getElementById('statusProgress');
const errorContainer = document.getElementById('errorContainer');
const errorContent = document.getElementById('errorContent');
const analysisContainer = document.getElementById('analysisContainer');
const dataCardsContainer = document.getElementById('dataCardsContainer');
const studentInfoBox = document.getElementById('studentInfoBox');

// Variável para polling
let pollingInterval = null;

// Event Listeners
studentForm.addEventListener('submit', handleStudentSubmit);
clearBtn.addEventListener('click', handleClear);
if (saveBtn) {
    saveBtn.addEventListener('click', handleSaveStudent);
}

// Setup dos checkboxes de redes sociais
document.querySelectorAll('.network-check').forEach(checkbox => {
    checkbox.addEventListener('change', function() {
        const networkItem = this.closest('.network-item');
        if (this.checked) {
            networkItem.classList.add('active');
        } else {
            networkItem.classList.remove('active');
        }
    });
});

// Função para criar cards com dados estruturados
function createDataCards(data) {
    let html = '';
    
    if (!data || typeof data !== 'object') {
        return '';
    }
    
    // Nome
    if (data.nome || data.name) {
        const name = data.nome || data.name;
        if (String(name).trim()) {
            html += `<div class="data-card"><h4>👤 Nome</h4><p>${String(name).trim()}</p></div>`;
        }
    }
    
    // Cargo
    if (data.cargo || data.current_position || data.position) {
        const position = data.cargo || data.current_position || data.position;
        if (String(position).trim()) {
            html += `<div class="data-card career"><h4>💼 Cargo Atual</h4><p>${String(position).trim()}</p></div>`;
        }
    }
    
    // Empresa
    if (data.empresa || data.company || data.current_company) {
        const company = data.empresa || data.company || data.current_company;
        if (String(company).trim()) {
            html += `<div class="data-card career"><h4>🏢 Empresa</h4><p>${String(company).trim()}</p></div>`;
        }
    }
    
    // Área
    if (data.área || data.area || data.field) {
        const field = data.área || data.area || data.field;
        if (String(field).trim()) {
            html += `<div class="data-card career"><h4>🎯 Área de Atuação</h4><p>${String(field).trim()}</p></div>`;
        }
    }
    
    // Localização
    if (data.localização || data.location || data.city) {
        const location = data.localização || data.location || data.city;
        if (String(location).trim()) {
            html += `<div class="data-card location"><h4>📍 Localização</h4><p>${String(location).trim()}</p></div>`;
        }
    }
    
    // Formação
    if (data.formação || data.education || data.degree) {
        const education = data.formação || data.education || data.degree;
        if (String(education).trim()) {
            html += `<div class="data-card education"><h4>🎓 Formação</h4><p>${String(education).trim()}</p></div>`;
        }
    }
    
    // Histórico
    if (data.histórico && Array.isArray(data.histórico) && data.histórico.length > 0) {
        const exp = data.histórico.map(item => {
            if (typeof item === 'string') return String(item).trim();
            if (typeof item === 'object' && item.descrição) return String(item.descrição).trim();
            if (typeof item === 'object' && item.description) return String(item.description).trim();
            return '';
        }).filter(x => x);
        
        if (exp.length > 0) {
            html += `<div class="data-card career"><h4>📜 Histórico Profissional</h4><p>${exp.join(', ')}</p></div>`;
        }
    }
    
    // Certificações
    if (data.certificações && Array.isArray(data.certificações) && data.certificações.length > 0) {
        const certs = data.certificações.map(cert => {
            if (typeof cert === 'string') return String(cert).trim();
            if (typeof cert === 'object' && cert.descrição) return String(cert.descrição).trim();
            if (typeof cert === 'object' && cert.nome) return String(cert.nome).trim();
            return '';
        }).filter(x => x);
        
        if (certs.length > 0) {
            html += `<div class="data-card education"><h4>📚 Certificações</h4><p>${certs.join(', ')}</p></div>`;
        }
    }
    
    // Impacto da Graduação
    if (data.impacto) {
        const impact = String(data.impacto).trim();
        if (impact) {
            html += `<div class="data-card impact"><h4>⭐ Impacto da Graduação</h4><p>${impact}</p></div>`;
        }
    }
    
    // Resumo Executivo
    if (data.resumo) {
        const summary = String(data.resumo).trim();
        if (summary) {
            html += `<div class="data-card summary"><h4>📊 Resumo Executivo</h4><p>${summary}</p></div>`;
        }
    }
    
    // Conclusões
    if (data.conclusões) {
        const conclusions = String(data.conclusões).trim();
        if (conclusions) {
            html += `<div class="data-card conclusions"><h4>🎯 Conclusões</h4><p>${conclusions}</p></div>`;
        }
    }
    
    // Redes Analisadas
    if (data.redes_analisadas && Array.isArray(data.redes_analisadas) && data.redes_analisadas.length > 0) {
        const networks = data.redes_analisadas.filter(n => String(n).trim());
        if (networks.length > 0) {
            html += `<div class="data-card info"><h4>🔗 Redes Analisadas</h4><p>${networks.join(', ')}</p></div>`;
        }
    }

    // Tempo de inserção
if (data.tempo_insercao_meses !== undefined && data.tempo_insercao_meses !== null) {
    html += `
    <div class="data-card impact">
        <h4>⏱️ Time-to-Hire</h4>
        <p>${data.tempo_insercao_meses} meses</p>
    </div>`;
}

// Nível de carreira
if (data.nivel_carreira) {
    html += `
    <div class="data-card career">
        <h4>📈 Nível</h4>
        <p>${data.nivel_carreira}</p>
    </div>`;
}

// Skills detectadas
if (data.skills_detectadas && data.skills_detectadas.length > 0) {
    html += `
    <div class="data-card skills">
        <h4>🛠️ Skills</h4>
        <p>${data.skills_detectadas.join(', ')}</p>
    </div>`;
}

// Gap de skills
if (data.skills_gap && data.skills_gap.length > 0) {
    html += `
    <div class="data-card impact">
        <h4>⚠️ Gap Tecnológico</h4>
        <p>${data.skills_gap.join(', ')}</p>
    </div>`;
}

// Região
if (data.regiao_profissional) {
    html += `
    <div class="data-card location">
        <h4>🌍 Região</h4>
        <p>${data.regiao_profissional}</p>
    </div>`;
}

// Regime de trabalho
if (data.regime_trabalho) {
    html += `
    <div class="data-card info">
        <h4>🏠 Regime</h4>
        <p>${data.regime_trabalho}</p>
    </div>`;
}
    
    return html;
}

// Função para exibir informações do aluno
function displayStudentInfo(name, course, year) {
    document.getElementById('studentNameDisplay').textContent = name;
    document.getElementById('courseDisplay').textContent = course ? `${course}` : 'Curso não informado';
    document.getElementById('yearDisplay').textContent = year ? `| Graduado em ${year}` : '';
    studentInfoBox.style.display = 'block';
}

// Função para enviar formulário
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
        if (url) {
            networkUrls[network] = url;
        }
    });

    if (!studentName || socialNetworks.length === 0) {
        alert('Por favor, preencha o nome do aluno e selecione pelo menos uma rede social');
        return;
    }

    // Desabilita o botão
    submitBtn.disabled = true;
    document.querySelector('.btn-text').style.display = 'none';
    document.querySelector('.btn-loader').style.display = 'flex';

    try {
        const response = await fetch('/api/execute', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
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
            submitBtn.disabled = false;
            document.querySelector('.btn-text').style.display = 'inline';
            document.querySelector('.btn-loader').style.display = 'none';
            return;
        }

        // Mostra informações do aluno
        displayStudentInfo(studentName, course, graduationYear);

        // Inicia polling do status
        startStatusPolling();

    } catch (error) {
        console.error('Erro:', error);
        alert('Erro ao enviar análise');
        submitBtn.disabled = false;
        document.querySelector('.btn-text').style.display = 'inline';
        document.querySelector('.btn-loader').style.display = 'none';
    }
}

// Função para iniciar polling do status
function startStatusPolling() {
    pollingInterval = setInterval(checkStatus, 1000);
}

// Função para verificar status
async function checkStatus() {
    try {
        const response = await fetch('/api/status');
        const status = await response.json();

        updateStatusDisplay(status);

        // Se não está mais rodando, para o polling
        if (!status.running) {
            clearInterval(pollingInterval);
            pollingInterval = null;
            submitBtn.disabled = false;
            document.querySelector('.btn-text').style.display = 'inline';
            document.querySelector('.btn-loader').style.display = 'none';
        }

    } catch (error) {
        console.error('Erro ao verificar status:', error);
    }
}

// Função para atualizar display do status
function updateStatusDisplay(status) {
    // Status de execução
    if (status.running) {
        statusRunning.textContent = 'Em análise...';
        statusRunning.className = 'status-value running';
    } else if (status.error) {
        statusRunning.textContent = 'Erro na análise';
        statusRunning.className = 'status-value error';
    } else if (status.extracted_content) {
        statusRunning.textContent = 'Análise concluída';
        statusRunning.className = 'status-value completed';
    } else {
        statusRunning.textContent = 'Aguardando';
        statusRunning.className = 'status-value';
    }

    // Progresso
    statusProgress.textContent = status.progress || '-';

    // Conteúdo extraído - exibe apenas os cards
    if (status.extracted_content && typeof status.extracted_content === 'object') {
        try {
            const dataCardsHtml = createDataCards(status.extracted_content);
            if (dataCardsHtml) {
                dataCardsContainer.innerHTML = dataCardsHtml;
                analysisContainer.style.display = 'block';
                
                // Mostra botão salvar se houver dados
                if (saveBtn) {
                    saveBtn.style.display = 'block';
                }
            }
        } catch (e) {
            console.error('Erro ao processar conteúdo extraído:', e);
            analysisContainer.style.display = 'none';
        }
    } else {
        analysisContainer.style.display = 'none';
        if (saveBtn) {
            saveBtn.style.display = 'none';
        }
    }

    // Erro
    if (status.error) {
        errorContent.textContent = status.error;
        errorContainer.style.display = 'block';
    } else {
        errorContainer.style.display = 'none';
    }
}

// Função para salvar informações do aluno
async function handleSaveStudent() {
    try {
        const studentName = document.getElementById('studentName').value;
        const studentEmail = document.getElementById('studentEmail').value;
        const graduationYear = document.getElementById('graduationYear').value;
        const course = document.getElementById('course').value;

        // Pega as redes selecionadas e URLs
        const selectedNetworks = [];
        const networkUrls = {};
        document.querySelectorAll('.network-check:checked').forEach(checkbox => {
            const network = checkbox.value;
            selectedNetworks.push(network);
            const url = document.querySelector(`input[data-network="${network}"][type="url"]`)?.value;
            if (url) {
                networkUrls[network] = url;
            }
        });

        // Pega os dados extraídos da última consulta
        const response = await fetch('/api/status');
        const status = await response.json();

        if (!status.extracted_content) {
            alert('Nenhuma informação para salvar. Execute a análise primeiro.');
            return;
        }

        // Prepara dados para salvar
        const saveData = {
            student_name: studentName || 'Sem Nome',
            student_email: studentEmail,
            graduation_year: graduationYear,
            course: course,
            networks: selectedNetworks,
            network_urls: networkUrls,
            extracted_content: status.extracted_content
        };

        // Envia para salvar
        saveBtn.disabled = true;
        saveBtn.textContent = '💾 Salvando...';

        const saveResponse = await fetch('/api/save', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify(saveData)
        });

        const saveResult = await saveResponse.json();

        if (saveResult.success) {
            // Mostra mensagem de sucesso
            saveStatus.style.display = 'block';
            saveStatus.textContent = `✅ ${saveResult.message}`;
            saveStatus.style.background = '#d4edda';
            saveStatus.style.borderColor = '#c3e6cb';
            saveStatus.style.color = '#155724';
            
            saveBtn.textContent = '💾 Salvo com Sucesso!';
            saveBtn.style.background = '#20c997';
            
            // Limpa a mensagem após 5 segundos
            setTimeout(() => {
                saveStatus.style.display = 'none';
                saveBtn.disabled = false;
                saveBtn.textContent = '💾 Salvar Informações';
                saveBtn.style.background = '';
            }, 5000);
        } else {
            // Mostra erro
            saveStatus.style.display = 'block';
            saveStatus.textContent = `❌ Erro: ${saveResult.message}`;
            saveStatus.style.background = '#f8d7da';
            saveStatus.style.borderColor = '#f5c6cb';
            saveStatus.style.color = '#721c24';
            
            saveBtn.disabled = false;
            saveBtn.textContent = '💾 Salvar Informações';
        }
    } catch (error) {
        console.error('Erro ao salvar aluno:', error);
        saveStatus.style.display = 'block';
        saveStatus.textContent = `❌ Erro: ${error.message}`;
        saveStatus.style.background = '#f8d7da';
        saveStatus.style.borderColor = '#f5c6cb';
        saveStatus.style.color = '#721c24';
        
        saveBtn.disabled = false;
        saveBtn.textContent = '💾 Salvar Informações';
    }
}

// Função para limpar status
async function handleClear() {
    try {
        await fetch('/api/clear', {
            method: 'POST'
        });

        // Limpa os displays
        studentForm.reset();
        statusRunning.textContent = 'Aguardando';
        statusRunning.className = 'status-value';
        statusProgress.textContent = '-';
        analysisContainer.style.display = 'none';
        errorContainer.style.display = 'none';
        studentInfoBox.style.display = 'none';
        dataCardsContainer.innerHTML = '';

        // Para polling se estiver rodando
        if (pollingInterval) {
            clearInterval(pollingInterval);
            pollingInterval = null;
        }

    } catch (error) {
        console.error('Erro ao limpar:', error);
    }
}

// Carrega status inicial ao abrir a página
window.addEventListener('load', checkStatus);
