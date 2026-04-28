// ===== ALUNOS TAB MANAGEMENT =====
// Variável para armazenar lista de alunos carregados
let allStudents = [];

// Carrega lista de alunos do servidor
async function loadAlunos() {
    const container = document.getElementById('alunosListContainer');
    const countEl = document.getElementById('alunosCount');

    if (!container) return;

    container.innerHTML = '<p class="text-gray-400 text-center py-8">Carregando alunos...</p>';

    try {
        const response = await fetch('/api/students');
        const data = await response.json();

        if (data.success) {
            allStudents = data.students || [];
            renderAlunos(allStudents);
            if (countEl) {
                countEl.textContent = `${allStudents.length} aluno(s) salvo(s)`;
            }
        } else {
            container.innerHTML = '<p class="text-red-500 text-center py-8">Erro ao carregar alunos.</p>';
        }
    } catch (error) {
        console.error('Erro ao carregar alunos:', error);
        container.innerHTML = '<p class="text-red-500 text-center py-8">Erro de conexão.</p>';
    }
}

// Renderiza a lista de alunos em cards
function renderAlunos(students) {
    const container = document.getElementById('alunosListContainer');
    if (!container) return;

    if (!students || students.length === 0) {
        container.innerHTML = `
            <div class="col-span-full text-center py-12">
                <p class="text-gray-400 text-5xl mb-4">📭</p>
                <p class="text-gray-500 text-lg">Nenhum aluno salvo ainda.</p>
                <p class="text-gray-400 text-sm mt-2">Execute uma análise e clique em "Salvar Informações" para adicionar alunos.</p>
            </div>
        `;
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

        // Badge de redes
        const networkBadges = networks.map(n =>
            `<span class="inline-block px-2 py-0.5 text-xs rounded-full bg-purple-100 text-purple-700 mr-1 mb-1">${n}</span>`
        ).join('');

        html += `
            <div class="student-list-card bg-white rounded-xl shadow-md border border-gray-100 overflow-hidden hover:shadow-lg transition-all duration-300 hover:-translate-y-1" data-student-id="${student.id}" data-student-name="${(student.student_name || '').toLowerCase()}">
                <div class="bg-gradient-to-r from-purple-600 to-indigo-600 px-5 py-3">
                    <h3 class="text-white font-bold text-lg truncate">${student.student_name || 'Sem Nome'}</h3>
                    <p class="text-purple-200 text-xs">${student.course || ''} ${student.graduation_year ? '• ' + student.graduation_year : ''}</p>
                </div>
                <div class="px-5 py-4">
                    ${cargo ? `<p class="text-sm text-gray-700 mb-1"><span class="font-semibold">💼</span> ${String(cargo).replace(/\\\\n/g, '').substring(0, 60)}</p>` : ''}
                    ${empresa ? `<p class="text-sm text-gray-700 mb-1"><span class="font-semibold">🏢</span> ${String(empresa).replace(/\\\\n/g, '').substring(0, 60)}</p>` : ''}
                    ${area ? `<p class="text-sm text-gray-700 mb-2"><span class="font-semibold">🎯</span> ${String(area).replace(/\\\\n/g, '').substring(0, 60)}</p>` : ''}
                    <div class="mb-2">${networkBadges}</div>
                    <p class="text-xs text-gray-400">${savedAt ? '📅 Salvo em ' + savedAt : ''}</p>
                </div>
                <div class="px-5 py-3 bg-gray-50 border-t border-gray-100 flex gap-2">
                    <button onclick="loadStudentIntoForm(${student.id})" class="flex-1 px-3 py-2 bg-gradient-to-r from-purple-500 to-indigo-500 text-white text-sm font-semibold rounded-lg hover:from-purple-600 hover:to-indigo-600 transition-all">
                        📋 Carregar
                    </button>
                    <button onclick="confirmDeleteStudent(${student.id}, '${(student.student_name || '').replace(/'/g, "\\'")}')" class="px-3 py-2 bg-red-50 text-red-600 text-sm font-semibold rounded-lg hover:bg-red-100 transition-all border border-red-200">
                        🗑️
                    </button>
                </div>
            </div>
        `;
    });

    container.innerHTML = html;
}

// Carrega um aluno no formulário de análise
async function loadStudentIntoForm(studentId) {
    try {
        const response = await fetch(`/api/students/${studentId}`);
        const data = await response.json();

        if (!data.success || !data.student) {
            alert('Erro ao carregar aluno.');
            return;
        }

        const student = data.student;

        // Preenche campos do formulário
        const nameField = document.getElementById('studentName');
        const emailField = document.getElementById('studentEmail');
        const yearField = document.getElementById('graduationYear');
        const courseField = document.getElementById('course');

        if (nameField) nameField.value = student.student_name || '';
        if (emailField) emailField.value = student.student_email || '';
        if (yearField) yearField.value = student.graduation_year || '';
        if (courseField) courseField.value = student.course || '';

        // Limpa todas as checkboxes e URLs primeiro
        document.querySelectorAll('.network-check').forEach(cb => {
            cb.checked = false;
            const item = cb.closest('.network-item');
            if (item) item.classList.remove('active');
        });
        document.querySelectorAll('.network-url').forEach(input => {
            input.value = '';
        });

        // Marca as redes sociais e preenche URLs
        const networks = student.networks || [];
        const networkUrls = student.network_urls || {};

        networks.forEach(network => {
            const checkbox = document.querySelector(`.network-check[value="${network}"]`);
            if (checkbox) {
                checkbox.checked = true;
                const item = checkbox.closest('.network-item');
                if (item) item.classList.add('active');
            }

            // Preenche URL se disponível
            if (networkUrls[network]) {
                const urlInput = document.querySelector(`input[data-network="${network}"][type="url"]`);
                if (urlInput) urlInput.value = networkUrls[network];
            }
        });

        // Mostra dados da última análise se disponíveis
        if (student.extracted_content && typeof createDataCards === 'function') {
            const dataCardsContainer = document.getElementById('dataCardsContainer');
            const analysisContainer = document.getElementById('analysisContainer');

            if (dataCardsContainer && analysisContainer) {
                const html = createDataCards(student.extracted_content);
                if (html) {
                    dataCardsContainer.innerHTML = html;
                    analysisContainer.style.display = 'block';
                }
            }

            // Mostra info do aluno
            if (typeof displayStudentInfo === 'function') {
                displayStudentInfo(student.student_name, student.course, student.graduation_year);
            }
        }

        // Muda para aba de análise
        if (typeof showTab === 'function') {
            showTab('analise');
        }

    } catch (error) {
        console.error('Erro ao carregar aluno:', error);
        alert('Erro ao carregar dados do aluno.');
    }
}

// Confirma e deleta um aluno
function confirmDeleteStudent(studentId, studentName) {
    if (confirm(`Deseja realmente excluir "${studentName}"?`)) {
        deleteStudentFromList(studentId);
    }
}

async function deleteStudentFromList(studentId) {
    try {
        const response = await fetch(`/api/students/${studentId}`, {
            method: 'DELETE'
        });
        const data = await response.json();

        if (data.success) {
            // Recarrega a lista
            loadAlunos();
        } else {
            alert('Erro ao excluir aluno: ' + (data.message || ''));
        }
    } catch (error) {
        console.error('Erro ao excluir aluno:', error);
        alert('Erro de conexão ao excluir aluno.');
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
        if (countEl) countEl.textContent = `${allStudents.length} aluno(s) salvo(s)`;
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
    if (countEl) countEl.textContent = `${filtered.length} de ${allStudents.length} aluno(s)`;
}

// Exporta funções para uso global
window.loadAlunos = loadAlunos;
window.loadStudentIntoForm = loadStudentIntoForm;
window.confirmDeleteStudent = confirmDeleteStudent;
window.deleteStudentFromList = deleteStudentFromList;
