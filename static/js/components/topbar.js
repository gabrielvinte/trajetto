import { NAV_ITEMS } from '../utils/constants.js';
import { refreshIcons } from '../utils/dom.js';

function findPage(pageId) {
    for (const section of NAV_ITEMS) {
        const item = section.items.find(i => i.id === pageId);
        if (item) return item;
    }
    return NAV_ITEMS[0].items[0];
}

export function renderTopbar(root, pageId, onNavigate) {
    const page = findPage(pageId);
    root.innerHTML = `
        <div class="topbar-left">
            <div>
                <h1 class="page-title">${page.title}</h1>
            </div>
        </div>
        <div class="topbar-actions">
            <div class="search-box">
                <i data-lucide="search"></i>
                <input id="globalSearch" type="search" placeholder="Buscar egresso, curso ou empresa" />
            </div>
            <button id="newAnalysisBtn" class="btn btn-primary"><i data-lucide="plus"></i> Nova análise</button>
        </div>
    `;
    root.querySelector('#newAnalysisBtn').addEventListener('click', () => onNavigate('analise'));
    root.querySelector('#globalSearch').addEventListener('keydown', (e) => {
        if (e.key === 'Enter' && e.currentTarget.value.trim()) {
            onNavigate('base', { query: e.currentTarget.value.trim() });
        }
    });
    refreshIcons();
}
