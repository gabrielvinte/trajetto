import { createDataCards } from './dataCards.js';
import { escapeHTML } from '../utils/sanitize.js';
import { refreshIcons } from '../utils/dom.js';

export function openEgressoDrawer(student) {
    const root = document.getElementById('drawerRoot');
    root.innerHTML = `
        <div class="drawer-overlay is-open" id="drawerOverlay"></div>
        <aside class="drawer is-open">
            <div class="drawer-header">
                <div>
                    <h2 style="margin:0">${escapeHTML(student.student_name || 'Egresso')}</h2>
                    <p class="card-description">${escapeHTML(student.course || 'Curso não informado')} ${student.graduation_year ? '• ' + escapeHTML(student.graduation_year) : ''}</p>
                </div>
                <button class="icon-button" id="drawerClose"><i data-lucide="x"></i></button>
            </div>
            <div class="drawer-body">${createDataCards(student.extracted_content || {})}</div>
        </aside>
    `;
    const close = () => { root.innerHTML = ''; };
    root.querySelector('#drawerClose').addEventListener('click', close);
    root.querySelector('#drawerOverlay').addEventListener('click', close);
    refreshIcons();
}
