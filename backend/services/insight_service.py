from typing import Any, Dict, List


def generate_report_insights(report: Dict[str, Any]) -> List[str]:
    insights: List[str] = []
    total = report.get("total_egressos", 0) or 0
    if total == 0:
        return ["Ainda não há base suficiente para gerar leitura institucional. Salve análises de egressos para ativar os insights."]

    insercao = report.get("percentual_insercao", 0) or 0
    impacto = report.get("impacto_medio", 0) or 0
    confianca = report.get("confianca_media", 0) or 0

    if insercao >= 70:
        insights.append("A base analisada indica boa inserção profissional entre os egressos com dados públicos disponíveis.")
    elif insercao >= 40:
        insights.append("A inserção profissional aparece em nível intermediário; recomenda-se ampliar a coleta e validar vínculos não públicos.")
    else:
        insights.append("A inserção profissional identificada é baixa ou pouco visível nos dados públicos analisados.")

    if impacto >= 70:
        insights.append("O impacto médio da graduação é relevante, com sinais consistentes de aderência entre formação e trajetória.")
    elif impacto >= 40:
        insights.append("O impacto médio é moderado; há evidências úteis, mas ainda com oportunidades de qualificação da base.")
    else:
        insights.append("O impacto médio é baixo ou inconclusivo; é necessário reforçar evidências e ampliar fontes.")

    if confianca < 45:
        insights.append("A confiança média das análises ainda é limitada. Priorize fontes com histórico profissional, datas e descrições de atividades.")

    top_area = (report.get("areas") or [{}])[0].get("area")
    if top_area:
        insights.append(f"A área com maior concentração de egressos mapeados é {top_area}.")

    return insights
