import { NAV_ITEMS } from '../utils/constants.js';
import { refreshIcons } from '../utils/dom.js';

function isMobile() {
    return window.matchMedia('(max-width: 860px)').matches;
}

function menuIsVisible(root) {
    if (isMobile()) return root.classList.contains('is-mobile-open');
    return !root.classList.contains('is-collapsed') && !document.body.classList.contains('sidebar-collapsed');
}

function updateToggleIcon(root) {
    const button = root.querySelector('#brandMenuToggle');
    if (!button) return;
    const icon = menuIsVisible(root) ? 'x' : 'menu';
    button.innerHTML = `<i data-lucide="${icon}"></i>`;
    button.title = menuIsVisible(root) ? 'Recolher menu' : 'Abrir menu';
    refreshIcons();
}

export function renderSidebar(root, currentPage, onNavigate, onToggleSidebar) {
    const sections = NAV_ITEMS.map(section => `
        <div>
            <div class="nav-section-title">${section.section}</div>
            <div class="nav-list">
                ${section.items.map(item => `
                    <button class="nav-button ${item.id === currentPage ? 'is-active' : ''}" data-page="${item.id}" title="${item.label}">
                        <i data-lucide="${item.icon}"></i>
                        <span class="nav-label">${item.label}</span>
                    </button>
                `).join('')}
            </div>
        </div>
    `).join('');

    root.innerHTML = `
        <div class="sidebar-brand">
            <div class="brand-identity">
                <div class="brand-mark">T</div>
                <div class="brand-copy">
                    <div class="brand-name">Trajetto</div>
                    <div class="brand-subtitle">Egressos</div>
                </div>
            </div>
            <button id="brandMenuToggle" class="brand-menu-toggle" type="button" aria-label="Alternar menu"></button>
        </div>
        <nav class="sidebar-nav">${sections}</nav>
    `;

    root.querySelectorAll('[data-page]').forEach(button => {
        button.addEventListener('click', () => onNavigate(button.dataset.page));
    });

    root.querySelector('#brandMenuToggle')?.addEventListener('click', () => {
        onToggleSidebar();
        updateToggleIcon(root);
    });

    updateToggleIcon(root);
    refreshIcons();
}

export function setupSidebarToggle() {
    const sidebar = document.getElementById('sidebar');
    const backdrop = document.getElementById('sidebarBackdrop');
    const mobile = () => window.matchMedia('(max-width: 860px)').matches;

    function closeMobile() {
        sidebar.classList.remove('is-mobile-open');
        backdrop.classList.remove('is-open');
    }

    function toggle() {
        if (mobile()) {
            sidebar.classList.toggle('is-mobile-open');
            backdrop.classList.toggle('is-open');
        } else {
            sidebar.classList.toggle('is-collapsed');
            document.body.classList.toggle('sidebar-collapsed');
        }
    }

    backdrop.addEventListener('click', closeMobile);
    return { toggle, closeMobile };
}
