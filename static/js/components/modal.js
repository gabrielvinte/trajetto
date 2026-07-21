export function confirmModal({ title, message, confirmLabel = 'Confirmar', cancelLabel = 'Cancelar' }) {
    return new Promise(resolve => {
        const root = document.getElementById('modalRoot');
        root.innerHTML = `
            <div class="modal-overlay">
                <div class="modal">
                    <h3 style="margin:0 0 8px">${title}</h3>
                    <p class="card-description">${message}</p>
                    <div class="modal-actions">
                        <button class="btn btn-secondary" id="modalCancel">${cancelLabel}</button>
                        <button class="btn btn-danger" id="modalConfirm">${confirmLabel}</button>
                    </div>
                </div>
            </div>
        `;
        root.querySelector('#modalCancel').addEventListener('click', () => { root.innerHTML = ''; resolve(false); });
        root.querySelector('#modalConfirm').addEventListener('click', () => { root.innerHTML = ''; resolve(true); });
    });
}
