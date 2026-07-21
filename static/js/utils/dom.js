export const $ = (selector, root = document) => root.querySelector(selector);
export const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

export function el(tag, attrs = {}, children = []) {
    const node = document.createElement(tag);
    Object.entries(attrs).forEach(([key, value]) => {
        if (key === 'class') node.className = value;
        else if (key === 'dataset') Object.assign(node.dataset, value);
        else if (key.startsWith('on') && typeof value === 'function') node.addEventListener(key.slice(2).toLowerCase(), value);
        else if (value !== undefined && value !== null) node.setAttribute(key, value);
    });
    const items = Array.isArray(children) ? children : [children];
    items.forEach(child => {
        if (child === undefined || child === null) return;
        node.appendChild(child instanceof Node ? child : document.createTextNode(String(child)));
    });
    return node;
}

export function setHTML(node, html) {
    if (node) node.innerHTML = html;
    refreshIcons();
}

export function refreshIcons() {
    if (window.lucide) window.lucide.createIcons();
}
