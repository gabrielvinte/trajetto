export function validateAnalysisForm(formData) {
    const errors = [];
    if (!formData.student_name?.trim()) errors.push('Informe o nome do egresso.');
    if (!formData.course?.trim()) errors.push('Informe o curso.');
    if (!formData.graduation_year?.trim()) errors.push('Informe o ano de formação.');
    if (!formData.social_networks?.length) errors.push('Selecione pelo menos uma fonte pública.');

    for (const network of formData.social_networks || []) {
        const url = formData.network_urls?.[network];
        if (!url?.trim()) errors.push(`Informe a URL da fonte selecionada: ${network}.`);
    }

    return errors;
}
