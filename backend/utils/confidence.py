from typing import Any, Dict, List

IMPORTANT_FIELDS = [
    "nome", "cargo_atual", "empresa_atual", "area_atuacao", "formacao",
    "historico_profissional", "tecnologias", "resumo_executivo", "evidencias"
]


def calculate_confidence(analysis: Dict[str, Any], raw_data: Dict[str, Any]) -> Dict[str, Any]:
    sources_with_data = 0
    for payload in (raw_data or {}).values():
        if isinstance(payload, dict) and not payload.get("erro") and not payload.get("integration_status"):
            sources_with_data += 1

    evidence_count = len(analysis.get("evidencias") or [])
    filled_fields = sum(1 for field in IMPORTANT_FIELDS if analysis.get(field))

    score = 0
    score += min(sources_with_data * 25, 40)
    score += min(evidence_count * 4, 35)
    score += min(filled_fields * 3, 25)
    score = min(score, 100)

    if score >= 75:
        level = "Alta"
    elif score >= 45:
        level = "Média"
    else:
        level = "Baixa"

    return {
        "score_confianca": score,
        "nivel_confianca": level,
        "fontes_com_dados": sources_with_data,
        "quantidade_evidencias": evidence_count,
        "campos_preenchidos": filled_fields,
    }
