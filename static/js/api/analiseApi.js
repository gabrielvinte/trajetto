import { apiRequest } from './apiClient.js';

export const analiseApi = {
    execute(payload) {
        return apiRequest('/api/execute', { method: 'POST', body: JSON.stringify(payload) });
    },
    status(analysisId) {
        return analysisId
            ? apiRequest(`/api/analises/${analysisId}/status`)
            : apiRequest('/api/status');
    },
    clear() {
        return apiRequest('/api/clear', { method: 'POST' });
    },
    save(payload) {
        return apiRequest('/api/save', { method: 'POST', body: JSON.stringify(payload) });
    },
};
