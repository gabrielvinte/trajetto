import { analiseApi } from '../api/analiseApi.js';
import { renderNetworkSelector, readNetworks } from '../components/networkSelector.js';
import { createDataCards } from '../components/dataCards.js';
import { validateAnalysisForm } from '../utils/validators.js';
import { refreshIcons } from '../utils/dom.js';

let polling = null;
let lastStatus = null;
let loadedStudent = null;

function formHTML() {
    return `
        <div class="form-grid">
            <section class="card">
                <div class="card-header"><div><h3 class="card-title">Dados da análise</h3></div></div>
                <form id="analysisForm" class="form-section">
                    <div class="field-grid">
                        <div class="field"><label>Nome do egresso *</label><input id="studentName" required placeholder="Ex: Maria Silva"></div>
                        <div class="field"><label>E-mail</label><input id="studentEmail" type="email" placeholder="Opcional"></div>
                        <div class="field"><label>Curso *</label><input id="course" required placeholder="Ex: Sistemas de Informação"></div>
                        <div class="field"><label>Ano de formação *</label><input id="graduationYear" required type="number" placeholder="Ex: 2026"></div>
                    </div>
                    <div>
                        <div class="card-header" style="margin:10px 0 12px"><div><h3 class="card-title" style="font-size:16px">Fontes públicas</h3></div></div>
                        <div id="networkSelector" class="network-grid"></div>
                    </div>
                    <div style="display:flex; gap:12px; flex-wrap:wrap">
                        <button class="btn btn-primary" id="submitBtn" type="submit"><i data-lucide="play"></i> Iniciar análise</button>
                        <button class="btn btn-secondary" id="clearBtn" type="button">Limpar</button>
                    </div>
                </form>
            </section>
            <aside class="card status-panel">
                <div class="card-header"><div><h3 class="card-title">Status</h3></div></div>
                <div class="status-line"><span>Estado</span><strong id="statusBadge" class="badge">Aguardando</strong></div>
                <div class="status-line"><span>Progresso</span><strong id="statusProgress">-</strong></div>
                <div class="status-line"><span>Egresso</span><strong id="statusStudent">-</strong></div>
                <div id="errorBox" class="hidden" style="margin-top:18px"><span class="badge danger">Falha</span><p id="errorText" class="card-description"></p></div>
                <button class="btn btn-primary hidden" id="saveBtn" style="width:100%; margin-top:18px">Salvar resultado</button>
            </aside>
        </div>
        <section id="resultSection" class="card hidden" style="margin-top:24px">
            <div class="card-header"><div><h3 class="card-title">Dados estruturados da análise</h3></div></div>
            <div id="resultCards"></div>
        </section>
    `;
}

function readForm(root) {
    const networks = readNetworks(root);
    return {
        student_name: root.querySelector('#studentName').value.trim(),
        student_email: root.querySelector('#studentEmail').value.trim(),
        course: root.querySelector('#course').value.trim(),
        graduation_year: root.querySelector('#graduationYear').value.trim(),
        ...networks,
    };
}

function fillFormFromStudent(root, student) {
    if (!student) return;
    root.querySelector('#studentName').value = student.student_name || '';
    root.querySelector('#studentEmail').value = student.student_email || '';
    root.querySelector('#course').value = student.course || '';
    root.querySelector('#graduationYear').value = student.graduation_year || '';

    const networks = student.networks || student.social_networks || [];
    const urls = student.network_urls || {};

    root.querySelectorAll('.network-check').forEach(check => {
        const selected = networks.includes(check.value) || Boolean(urls[check.value]);
        check.checked = selected;
        const card = check.closest('.network-card');
        const urlInput = root.querySelector(`.network-url[data-network="${CSS.escape(check.value)}"]`);
        if (urlInput) {
            urlInput.value = urls[check.value] || '';
            urlInput.classList.toggle('hidden', !selected);
        }
        if (card) card.classList.toggle('is-selected', selected);
    });
}

function clearResult(root) {
    root.querySelector('#resultCards').innerHTML = '';
    root.querySelector('#resultSection').classList.add('hidden');
    root.querySelector('#saveBtn').classList.add('hidden');
}

function setStatus(root, status) {
    lastStatus = status;
    root.querySelector('#statusProgress').textContent = status.progress || '-';
    root.querySelector('#statusStudent').textContent = status.student_data?.name || '-';
    const badge = root.querySelector('#statusBadge');
    badge.className = 'badge';
    if (status.running) { badge.classList.add('warning'); badge.textContent = 'Processando'; }
    else if (status.error) { badge.classList.add('danger'); badge.textContent = 'Falha'; }
    else if (status.extracted_content) { badge.classList.add('success'); badge.textContent = 'Concluído'; }
    else { badge.textContent = 'Aguardando'; }

    const errorBox = root.querySelector('#errorBox');
    if (status.error) {
        root.querySelector('#errorText').textContent = status.error;
        errorBox.classList.remove('hidden');
    } else errorBox.classList.add('hidden');

    if (status.extracted_content) {
        root.querySelector('#resultCards').innerHTML = createDataCards(status.extracted_content);
        root.querySelector('#resultSection').classList.remove('hidden');
        root.querySelector('#saveBtn').classList.remove('hidden');
    } else if (!status.running) {
        clearResult(root);
    }
    refreshIcons();
}

function setLoadedStudent(root, student) {
    loadedStudent = student || null;
    if (!loadedStudent) return;

    fillFormFromStudent(root, loadedStudent);

    setStatus(root, {
        running: false,
        error: null,
        progress: 'Registro carregado da base. Ajuste os dados ou clique em Iniciar análise para refazer.',
        extracted_content: loadedStudent.extracted_content || null,
        raw_data: loadedStudent.raw_data || {},
        student_data: {
            name: loadedStudent.student_name || '',
            email: loadedStudent.student_email || '',
            course: loadedStudent.course || '',
            graduation_year: loadedStudent.graduation_year || '',
        },
    });
}

export function renderAnalisePage(root, navigate, params = {}) {
    root.innerHTML = formHTML();
    renderNetworkSelector(root.querySelector('#networkSelector'));
    const form = root.querySelector('#analysisForm');

    if (params.student) {
        setLoadedStudent(root, params.student);
    } else {
        loadedStudent = null;
    }

    form.addEventListener('submit', async (event) => {
        event.preventDefault();
        const payload = readForm(root);
        const errors = validateAnalysisForm(payload);
        if (errors.length) { alert(errors.join('\n')); return; }
        root.querySelector('#submitBtn').disabled = true;
        clearResult(root);
        setStatus(root, {
            running: true,
            error: null,
            progress: 'Análise iniciada. Coletando dados públicos...',
            extracted_content: null,
            student_data: {
                name: payload.student_name,
                email: payload.student_email,
                course: payload.course,
                graduation_year: payload.graduation_year,
            },
        });
        try {
            const res = await analiseApi.execute(payload);
            const id = res.analysis_id;
            if (polling) clearInterval(polling);
            polling = setInterval(async () => {
                const status = await analiseApi.status(id);
                setStatus(root, status);
                if (!status.running) {
                    clearInterval(polling);
                    polling = null;
                    root.querySelector('#submitBtn').disabled = false;
                }
            }, 1100);
        } catch (e) {
            alert(e.message);
            root.querySelector('#submitBtn').disabled = false;
            setStatus(root, { running: false, error: e.message, progress: 'Falha ao iniciar análise', student_data: { name: payload.student_name } });
        }
    });

    root.querySelector('#clearBtn').addEventListener('click', async () => {
        if (polling) clearInterval(polling);
        lastStatus = null;
        loadedStudent = null;
        await analiseApi.clear();
        renderAnalisePage(root, navigate);
    });

    root.querySelector('#saveBtn').addEventListener('click', async () => {
        if (!lastStatus?.extracted_content) {
            alert('Não existe resultado de análise para salvar.');
            return;
        }

        const saveButton = root.querySelector('#saveBtn');
        const originalText = saveButton.textContent;
        const formData = readForm(root);

        const payload = {
            id: loadedStudent?.id || undefined,
            ...formData,
            networks: formData.social_networks,
            extracted_content: lastStatus.extracted_content,
            raw_data: lastStatus.raw_data || loadedStudent?.raw_data || {},
        };

        try {
            saveButton.disabled = true;
            saveButton.textContent = 'Salvando...';

            const response = await analiseApi.save(payload);

            if (!response.success) {
                throw new Error(response.message || 'Falha ao salvar registro.');
            }

            if (response.student) {
                loadedStudent = response.student;
            }

            saveButton.textContent = 'Resultado salvo';
            setTimeout(() => {
                saveButton.textContent = originalText || 'Salvar resultado';
                saveButton.disabled = false;
            }, 1800);
        } catch (error) {
            saveButton.disabled = false;
            saveButton.textContent = originalText || 'Salvar resultado';
            alert(`Erro ao salvar: ${error.message}`);
        }
    });

    refreshIcons();
}
