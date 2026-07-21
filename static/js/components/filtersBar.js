export function filtersBar() {
    return `
        <div class="filters-bar">
            <input id="filterSearch" placeholder="Buscar por nome, curso, empresa ou área" />
            <select id="filterCourse"><option value="">Todos os cursos</option></select>
            <select id="filterYear"><option value="">Todos os anos</option></select>
            <select id="filterImpact"><option value="">Todos os impactos</option><option>Alto</option><option>Relevante</option><option>Moderado</option><option>Baixo</option></select>
            <select id="filterConfidence"><option value="">Todas as confianças</option><option>Alta</option><option>Média</option><option>Baixa</option></select>
        </div>
    `;
}

export function populateFilterOptions(root, students) {
    const courses = [...new Set(students.map(s => s.course).filter(Boolean))].sort();
    const years = [...new Set(students.map(s => String(s.graduation_year || '')).filter(Boolean))].sort();
    const courseSelect = root.querySelector('#filterCourse');
    const yearSelect = root.querySelector('#filterYear');
    courseSelect.insertAdjacentHTML('beforeend', courses.map(c => `<option>${c}</option>`).join(''));
    yearSelect.insertAdjacentHTML('beforeend', years.map(y => `<option>${y}</option>`).join(''));
}

export function readFilters(root) {
    return {
        query: root.querySelector('#filterSearch')?.value.toLowerCase().trim() || '',
        course: root.querySelector('#filterCourse')?.value || '',
        year: root.querySelector('#filterYear')?.value || '',
        impact: root.querySelector('#filterImpact')?.value || '',
        confidence: root.querySelector('#filterConfidence')?.value || '',
    };
}
