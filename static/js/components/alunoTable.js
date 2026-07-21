function safe(value) {
    return String(value ?? '')
        .replaceAll('&', '&amp;')
        .replaceAll('<', '&lt;')
        .replaceAll('>', '&gt;')
        .replaceAll('"', '&quot;')
        .replaceAll("'", '&#039;');
}

function getContent(student) {
    return student.extracted_content || student.content || {};
}

function getImpactLabel(content) {
    const nivel = content.nivel_impacto || 'Não avaliado';
    const score = content.score_impacto || content.media_score || null;

    if (score !== null && score !== undefined && score !== '') {
        return `${nivel} ${score}`;
    }

    return nivel;
}

function getImpactClass(content) {
    const nivel = String(content.nivel_impacto || '').toLowerCase();

    if (nivel.includes('alto') || nivel.includes('relevante')) {
        return 'success';
    }

    if (nivel.includes('moderado') || nivel.includes('médio') || nivel.includes('medio')) {
        return 'warning';
    }

    if (nivel.includes('baixo')) {
        return 'danger';
    }

    return '';
}

function getConfidenceLabel(content) {
    return content.nivel_confianca || content.confianca || 'Não avaliada';
}

function firstValue(value) {
    if (!value) return '';

    let text = String(value).trim();

    const separators = [
        /\s*;\s*/i,
        /\s*\|\s*/i,
        /\s*,?\s*também consta\s+/i,
        /\s*,?\s*também\s+/i,
        /\s+e\s+(?=Bolsista\b)/i,
        /\s+e\s+(?=Pesquisador\b)/i,
        /\s+e\s+(?=Diretor\b)/i,
        /\s+e\s+(?=Desenvolvedor\b)/i,
        /\s+e\s+(?=Analista\b)/i,
        /\s+e\s+(?=Estagiário\b)/i,
        /\s+e\s+(?=Professor\b)/i,
        /\s+e\s+(?=Coordenador\b)/i,
        /\s+e\s+(?=Gerente\b)/i,
        /\s+e\s+(?=Consultor\b)/i,
    ];

    for (const separator of separators) {
        text = text.split(separator)[0].trim();
    }

    return text;
}

function getPrimaryPosition(content) {
    const historico = Array.isArray(content.historico_profissional)
        ? content.historico_profissional
        : [];

    /*
     * Prioriza o último vínculo profissional válido,
     * normalmente correspondente ao cargo mais recente.
     */
    const experienciaAtual = [...historico]
        .reverse()
        .find(item => item?.cargo || item?.empresa);

    if (experienciaAtual) {
        return {
            cargo: firstValue(experienciaAtual.cargo) || 'Cargo não identificado',
            empresa: firstValue(experienciaAtual.empresa),
        };
    }

    /*
     * Usa os campos resumidos somente quando não existe
     * histórico profissional estruturado.
     */
    return {
        cargo: firstValue(content.cargo_atual || content.cargo)
            || 'Cargo não identificado',

        empresa: firstValue(content.empresa_atual || content.empresa),
    };
}

function getUpdatedAt(student) {
    const value = student.updated_at || student.saved_at || student.created_at || '';

    if (!value) return '-';

    try {
        const date = new Date(value);
        if (Number.isNaN(date.getTime())) return value;

        return date.toLocaleDateString('pt-BR');
    } catch {
        return value;
    }
}

function rowHTML(student) {
    const content = getContent(student);

    const id = safe(student.id);
    const name = safe(student.student_name || student.nome || 'Sem nome');
    const course = safe(student.course || student.curso || 'Curso não informado');
    const year = safe(student.graduation_year || student.ano_formacao || '-');

    const primaryPosition = getPrimaryPosition(content);

    const primaryRole = safe(primaryPosition.cargo);
    const primaryCompany = safe(primaryPosition.empresa);

    const impactLabel = safe(getImpactLabel(content));
    const impactClass = safe(getImpactClass(content));

    const confidence = safe(getConfidenceLabel(content));
    const updatedAt = safe(getUpdatedAt(student));

    return `
        <article class="egresso-row" data-student-id="${id}">
            <div class="egresso-cell">
                <span class="egresso-label">Egresso</span>
                <div class="egresso-name">${name}</div>
                <div class="egresso-meta">${course} • ${year}</div>
            </div>

            <div class="egresso-cell">
    <span class="egresso-label">Cargo principal</span>

    <div
        class="egresso-main-text"
        title="${primaryRole}"
    >
        ${primaryRole}
    </div>
    ${
        primaryCompany
            ? `
                <div
                    class="egresso-sub-text"
                    title="${primaryCompany}"
                >
                    ${primaryCompany}
                </div>
            `
            : ''
    }
    </div>

            <div class="egresso-cell">
                <span class="egresso-label">Impacto</span>
                <span class="badge ${impactClass}">${impactLabel}</span>
            </div>

            <div class="egresso-cell">
                <span class="egresso-label">Confiança</span>
                <span class="badge">${confidence}</span>
            </div>

            <div class="egresso-cell">
                <span class="egresso-label">Atualização</span>
                <div class="egresso-meta">${updatedAt}</div>
            </div>

            <div class="egresso-cell">
                <span class="egresso-label">Ações</span>
                <div class="egresso-actions">
                    <button type="button" class="btn btn-secondary" data-action="refazer" data-id="${id}">
                        Refazer
                    </button>
                    <button type="button" class="btn btn-secondary" data-action="detalhes" data-id="${id}">
                        Detalhes
                    </button>
                    <button type="button" class="btn btn-danger-soft" data-action="excluir" data-id="${id}">
                        Excluir
                    </button>
                </div>
            </div>
        </article>
    `;
}

function bindActions(container, handlers = {}) {
    container.querySelectorAll('[data-action]').forEach(button => {
        button.addEventListener('click', () => {
            const action = button.dataset.action;
            const id = button.dataset.id;

            if (action === 'refazer' && typeof handlers.onRefazer === 'function') {
                handlers.onRefazer(id);
            }

            if (action === 'detalhes' && typeof handlers.onDetalhes === 'function') {
                handlers.onDetalhes(id);
            }

            if (action === 'excluir' && typeof handlers.onExcluir === 'function') {
                handlers.onExcluir(id);
            }
        });
    });
}

export function renderAlunoTable(container, students = [], handlers = {}) {
    if (!container) return;

    if (!students.length) {
        container.innerHTML = `
            <div class="egresso-empty">
                Nenhum egresso encontrado.
            </div>
        `;
        return;
    }

    container.innerHTML = `
        <div class="egressos-list">
            ${students.map(rowHTML).join('')}
        </div>
    `;

    bindActions(container, handlers);
}

export function renderAlunosTable(container, students = [], handlers = {}) {
    return renderAlunoTable(container, students, handlers);
}

export function renderEgressosTable(container, students = [], handlers = {}) {
    return renderAlunoTable(container, students, handlers);
}

/**
 * Export mantido para compatibilidade com relatoriosPage.js.
 */
export function alunoTable(container, students = [], handlers = {}) {
    return renderAlunoTable(container, students, handlers);
}