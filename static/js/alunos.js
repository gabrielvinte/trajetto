// ===== ALUNOS TAB MANAGEMENT =====
let allStudents = [];

async function loadAlunos() {
    const container = document.getElementById('alunosListContainer');
    const countEl = document.getElementById('alunosCount');

    if (!container) return;

    container.innerHTML = `
        <div class="col-span-full flex justify-center py-8">
            <i data-lucide="loader-2" class="w-8 h-8 text-blue-500 animate-spin"></i>
        </div>`;
    if(window.lucide) lucide.createIcons();

    try {
        const response = await fetch('/api/students');
        const data = await response.json();

        if (data.success) {
            allStudents = data.students || [];
            renderAlunos(allStudents);
            if (countEl) countEl.textContent = `${allStudents.length} perfis mapeados`;
        } else {
            container.innerHTML = '<p class="text-red-500 text-center py-8 font-medium">Erro ao carregar base de talentos.</p>';
        }
    } catch (error) {
        console.error('Erro ao carregar alunos:', error);
        container.innerHTML = '<p class="text-red-500 text-center py-8 font-medium">Erro de conexão com o servidor.</p>';
    }
}

function renderAlunos(students) {
    const container = document.getElementById('alunosListContainer');
    if (!container) return;

    if (!students || students.length === 0) {
        container.innerHTML = `
            <div class="col-span-full text-center py-16 bg-slate-50 rounded-xl border border-dashed border-slate-300">
                <i data-lucide="users" class="w-12 h-12 text-slate-300 mx-auto mb-4"></i>
                <p class="text-slate-600 font-medium text-lg">Nenhum talento mapeado ainda.</p>
                <p class="text-slate-400 text-sm mt-1">Execute uma análise e salve as informações para construir seu diretório.</p>
            </div>
        `;
        if(window.lucide) lucide.createIcons();
        return;
    }

    let html = '';
    students.forEach(student => {
        const content = student.extracted_content || {};
        const cargo = content.cargo || content.current_position || '';
        const empresa = content.empresa || content.company || '';
        const area = content.área || content.area || '';
        const savedAt = student.saved_at || '';
        const networks = student.networks || [];

        const networkBadges = networks.map(n =>
            `<span class="inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium bg-blue-50 text-blue-700 border border-blue-200 mr-1 mb-1">${n}</span>`
        ).join('');

        html += `
            <div class="bg-white rounded-xl shadow-sm border border-slate-200 overflow-hidden hover:shadow-md hover:border-blue-300 transition-all flex flex-col group" data-student-id="${student.id}">
                <div class="px-5 py-4 border-b border-slate-100 bg-slate-50/50 flex justify-between items-start">
                    <div>
                        <h3 class="text-slate-800 font-bold text-lg truncate group-hover:text-blue-600 transition-colors">${student.student_name || 'Sem Nome'}</h3>
                        <p class="text-slate-500 text-xs font-semibold uppercase tracking-wider mt-1">
                            ${student.course || ''} ${student.graduation_year ? '• ' + student.graduation_year : ''}
                        </p>
                    </div>
                </div>
                
                <div class="px-5 py-4 flex-grow space-y-3">
                    ${cargo ? `
                    <div class="flex items-start gap-2 text-sm text-slate-600">
                        <i data-lucide="briefcase" class="w-4 h-4 text-slate-400 mt-0.5 shrink-0"></i> 
                        <span class="line-clamp-2">${String(cargo).replace(/\\\\n/g, '')}</span>
                    </div>` : ''}
                    
                    ${empresa ? `
                    <div class="flex items-start gap-2 text-sm text-slate-600">
                        <i data-lucide="building" class="w-4 h-4 text-slate-400 mt-0.5 shrink-0"></i> 
                        <span class="line-clamp-2">${String(empresa).replace(/\\\\n/g, '')}</span>
                    </div>` : ''}
                    
                    ${area ? `
                    <div class="flex items-start gap-2 text-sm text-slate-600">
                        <i data-lucide="target" class="w-4 h-4 text-slate-400 mt-0.5 shrink-0"></i> 
                        <span class="line-clamp-2">${String(area).replace(/\\\\n/g, '')}</span>
                    </div>` : ''}
                    
                    <div class="pt-2 flex flex-wrap gap-1">${networkBadges}</div>
                </div>

                <div class="px-5 py-3 bg-slate-50 border-t border-slate-100 flex items-center justify-between gap-3">
                    <p class="text-xs text-slate-400 font-medium">${savedAt ? 'Salvo em ' + savedAt : ''}</p>
                    <div class="flex gap-2">
                        <button onclick="loadStudentIntoForm(${student.id})" class="p-2 bg-white text-slate-600 hover:text-blue-600 hover:bg-blue-50 border border-slate-200 rounded-lg transition-colors" title="Carregar Análise">
                            <i data-lucide="external-link" class="w-4 h-4"></i>
                        </button>
                        <button onclick="confirmDeleteStudent(${student.id}, '${(student.student_name || '').replace(/'/g, "\\'")}')" class="p-2 bg-white text-slate-400 hover:text-red-600 hover:bg-red-50 border border-slate-200 rounded-lg transition-colors" title="Excluir">
                            <i data-lucide="trash-2" class="w-4 h-4"></i>
                        </button>
                    </div>
                </div>
            </div>
        `;
    });

    container.innerHTML = html;
    if(window.lucide) lucide.createIcons();
}

async function loadStudentIntoForm(studentId) {
    try {
        const response = await fetch(`/api/students/${studentId}`);
        const data = await response.json();

        if (!data.success || !data.student) {
            alert('Erro ao carregar dados do profissional.');
            return;
        }

        const student = data.student;

        // Preenche campos do formulário
        if (document.getElementById('studentName')) document.getElementById('studentName').value = student.student_name || '';
        if (document.getElementById('studentEmail')) document.getElementById('studentEmail').value = student.student_email || '';
        if (document.getElementById('graduationYear')) document.getElementById('graduationYear').value = student.graduation_year || '';
        if (document.getElementById('course')) document.getElementById('course').value = student.course || '';

        // Limpa todas as checkboxes e URLs
        document.querySelectorAll('.network-check').forEach(cb => {
            cb.checked = false;
            const item = cb.closest('.network-item');
            if (item) item.classList.remove('border-blue-400', 'bg-blue-50/30');
        });
        document.querySelectorAll('.network-url').forEach(input => {
            input.value = '';
            input.classList.add('hidden');
        });

        // Marca as redes sociais e preenche URLs
        const networks = student.networks || [];
        const networkUrls = student.network_urls || {};

        networks.forEach(network => {
            const checkbox = document.querySelector(`.network-check[value="${network}"]`);
            if (checkbox) {
                checkbox.checked = true;
                const item = checkbox.closest('.network-item');
                if (item) item.classList.add('border-blue-400', 'bg-blue-50/30');
            }

            if (networkUrls[network]) {
                const urlInput = document.querySelector(`input[data-network="${network}"][type="url"]`);
                if (urlInput) {
                    urlInput.value = networkUrls[network];
                    urlInput.classList.remove('hidden');
                }
            }
        });

        // Mostra dados estruturados
        if (student.extracted_content && typeof createDataCards === 'function') {
            const dataCardsContainer = document.getElementById('dataCardsContainer');
            const analysisContainer = document.getElementById('analysisContainer');

            if (dataCardsContainer && analysisContainer) {
                const html = createDataCards(student.extracted_content);
                if (html) {
                    dataCardsContainer.innerHTML = html;
                    analysisContainer.classList.remove('hidden');
                    if(window.lucide) lucide.createIcons();
                }
            }

            if (typeof displayStudentInfo === 'function') {
                displayStudentInfo(student.student_name, student.course, student.graduation_year);
            }
        }

        // Retorna para a aba de Análise
        if (typeof showTab === 'function') {
            showTab('analise');
        }

    } catch (error) {
        console.error('Erro ao carregar aluno:', error);
        alert('Erro ao carregar dados na interface.');
    }
}

function confirmDeleteStudent(studentId, studentName) {
    if (confirm(`Deseja remover permanentemente os dados de "${studentName}" do diretório?`)) {
        deleteStudentFromList(studentId);
    }
}

async function deleteStudentFromList(studentId) {
    try {
        const response = await fetch(`/api/students/${studentId}`, { method: 'DELETE' });
        const data = await response.json();

        if (data.success) {
            loadAlunos();
        } else {
            alert('Erro ao excluir: ' + (data.message || ''));
        }
    } catch (error) {
        console.error('Erro ao excluir aluno:', error);
        alert('Erro de conexão ao excluir registro.');
    }
}

// Filtro de busca
const searchInput = document.getElementById('searchAlunos');
if (searchInput) {
    searchInput.addEventListener('input', function () {
        const query = this.value.toLowerCase().trim();
        filterAlunos(query);
    });
}

function filterAlunos(query) {
    if (!query) {
        renderAlunos(allStudents);
        const countEl = document.getElementById('alunosCount');
        if (countEl) countEl.textContent = `${allStudents.length} perfis mapeados`;
        return;
    }

    const filtered = allStudents.filter(s => {
        const name = (s.student_name || '').toLowerCase();
        const course = (s.course || '').toLowerCase();
        const content = s.extracted_content || {};
        const cargo = (content.cargo || '').toLowerCase();
        const empresa = (content.empresa || '').toLowerCase();
        return name.includes(query) || course.includes(query) || cargo.includes(query) || empresa.includes(query);
    });

    renderAlunos(filtered);
    const countEl = document.getElementById('alunosCount');
    if (countEl) countEl.textContent = `${filtered.length} resultados encontrados`;
}

window.loadAlunos = loadAlunos;
window.loadStudentIntoForm = loadStudentIntoForm;
window.confirmDeleteStudent = confirmDeleteStudent;
window.deleteStudentFromList = deleteStudentFromList;