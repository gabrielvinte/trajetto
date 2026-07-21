import { renderAlunoTable } from '../components/alunoTable.js';
import { alunosApi } from '../api/alunosApi.js';

let allStudents = [];

export async function renderBaseEgressosPage(
    container,
    navigate,
    params = {}
) {
    container.innerHTML = `
        <section class="page-section">
            <div id="tableContainer"></div>
        </section>
    `;

    const tableContainer = container.querySelector('#tableContainer');

    async function loadBaseEgressos() {
        allStudents = await alunosApi.list();

        const filteredStudents = allStudents;

        renderAlunoTable(tableContainer, filteredStudents, {
            onRefazer: async (id) => {
                const student = allStudents.find(
                    item => String(item.id) === String(id)
                );

                if (!student) {
                    alert('Registro não encontrado.');
                    return;
                }

                navigate('analise', { student });
            },

            onDetalhes: async (id) => {
                const student = allStudents.find(
                    item => String(item.id) === String(id)
                );

                if (!student) {
                    alert('Registro não encontrado.');
                    return;
                }

                openStudentDrawer(student);
            },

            onExcluir: async (id) => {
                if (!confirm('Deseja excluir este egresso?')) {
                    return;
                }

                await alunosApi.remove(id);
                await loadBaseEgressos();
            },
        });
    }

    await loadBaseEgressos();
}