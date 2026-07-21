import { NETWORKS } from '../utils/constants.js';
import { refreshIcons } from '../utils/dom.js';

export function renderNetworkSelector(root) {
    root.innerHTML = NETWORKS.map(net => `
        <div class="network-card" data-network-card="${net.name}">
            <label class="network-header">
                <input type="checkbox" class="network-check" value="${net.name}">
                <span>${net.name}</span>
            </label>
            <input type="url" class="network-url hidden" data-network="${net.name}" placeholder="${net.placeholder}">
        </div>
    `).join('');

    root.querySelectorAll('.network-card').forEach(card => {
        const checkbox = card.querySelector('.network-check');
        const url = card.querySelector('.network-url');
        card.addEventListener('click', (event) => {
            if (event.target === url || event.target === checkbox) return;
            checkbox.checked = !checkbox.checked;
            update();
        });
        checkbox.addEventListener('change', update);
        function update() {
            card.classList.toggle('is-selected', checkbox.checked);
            url.classList.toggle('hidden', !checkbox.checked);
        }
    });
    refreshIcons();
}

export function readNetworks(root = document) {
    const social_networks = [];
    const network_urls = {};
    root.querySelectorAll('.network-check:checked').forEach(check => {
        const network = check.value;
        social_networks.push(network);
        const url = root.querySelector(`.network-url[data-network="${CSS.escape(network)}"]`)?.value || '';
        if (url) network_urls[network] = url;
    });
    return { social_networks, network_urls };
}
