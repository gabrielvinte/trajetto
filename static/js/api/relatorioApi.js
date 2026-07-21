import { apiRequest } from './apiClient.js';

export const relatorioApi = {
    dashboard() { return apiRequest('/api/dashboard'); },
    relatorio() { return apiRequest('/api/relatorio'); },
    metodologia() { return apiRequest('/api/metodologia'); },
};
