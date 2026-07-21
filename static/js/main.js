import { renderSidebar, setupSidebarToggle } from './components/sidebar.js';
import { renderTopbar } from './components/topbar.js';
import { renderAnalisePage } from './pages/analisePage.js';
import { renderBaseEgressosPage } from './pages/baseEgressosPage.js';
import { renderRelatoriosPage } from './pages/relatoriosPage.js';
import { refreshIcons } from './utils/dom.js';

const pageContent = document.getElementById('pageContent');
const sidebar = document.getElementById('sidebar');
const topbar = document.getElementById('topbar');
const sidebarToggle = setupSidebarToggle();
let currentPage = 'analise';

const routes = {
    analise: renderAnalisePage,
    base: renderBaseEgressosPage,
    relatorios: renderRelatoriosPage,
};

export async function navigate(pageId, params = {}) {
    currentPage = routes[pageId] ? pageId : 'analise';
    renderSidebar(sidebar, currentPage, navigate, sidebarToggle.toggle);
    renderTopbar(topbar, currentPage, navigate);
    sidebarToggle.closeMobile();
    try {
        await routes[currentPage](pageContent, navigate, params);
    } catch (error) {
        pageContent.innerHTML = `<div class="empty-state"><strong>Erro ao carregar página.</strong><br>${error.message}</div>`;
    }
    refreshIcons();
}

window.Trajetto = { navigate };
navigate('analise');
