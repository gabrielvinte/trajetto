import { apiRequest } from './apiClient.js';

export const alunosApi = {
    async list() {
        const response = await apiRequest('/api/students');

        if (Array.isArray(response)) {
            return response;
        }

        return response.students || response.egressos || [];
    },

    get(id) {
        return apiRequest(`/api/students/${id}`);
    },

    remove(id) {
        return apiRequest(`/api/students/${id}`, {
            method: 'DELETE',
        });
    },
};