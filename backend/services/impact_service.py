import json
from typing import Any, Dict, List
from backend.utils.normalization import ensure_list, extract_years, unique_list
from backend.utils.confidence import calculate_confidence

TECH_TERMS = {
    "api", "backend", "frontend", "software", "sistema", "sistemas", "dados", "python", "java", "javascript",
    "typescript", "react", "node", "fastapi", "flask", "spring", "sql", "mysql", "postgresql", "docker", "git",
    "github", "banco de dados", "desenvolvimento", "programação", "computação", "tecnologia"
}
LEADERSHIP_TERMS = {"diretor", "coord", "coordenador", "gerente", "lead", "lider", "líder", "gestor", "head"}
RESEARCH_TERMS = {"pesquisa", "pesquisador", "iniciação científica", "científica", "cientifico", "científico"}


def _text(data: Dict[str, Any]) -> str:
    return json.dumps(data, ensure_ascii=False).lower()


def _cap(score: float) -> int:
    return max(0, min(int(round(score)), 100))


def _impact_level(score: int) -> str:
    if score >= 85:
        return "Alto"
    if score >= 70:
        return "Relevante"
    if score >= 40:
        return "Moderado"
    return "Baixo"


def _tempo_insercao(analysis: Dict[str, Any], graduation_year: Any) -> Dict[str, Any]:
    grad_years = extract_years(graduation_year)
    grad = grad_years[-1] if grad_years else None
    first = analysis.get("ano_primeiro_emprego")
    if first is None:
        years = extract_years(" ".join([
            str(analysis.get("primeiro_emprego") or ""),
            json.dumps(analysis.get("historico_profissional") or [], ensure_ascii=False),
        ]))
        first = min(years) if years else None

    if grad is None or first is None:
        return {"ano_primeiro_emprego_calculado": first, "tempo_insercao_meses": None, "tempo_insercao_label": "Não identificado"}

    months = (int(first) - int(grad)) * 12
    if months < 0:
        label = "Durante a graduação"
    elif months == 0:
        label = "No ano de formação"
    elif months == 12:
        label = "12 meses"
    else:
        label = f"{months} meses"
    return {"ano_primeiro_emprego_calculado": first, "tempo_insercao_meses": months, "tempo_insercao_label": label}


def calculate_impact(analysis: Dict[str, Any], raw_data: Dict[str, Any], student_info: Dict[str, Any]) -> Dict[str, Any]:
    analysis = dict(analysis or {})
    text = _text(analysis)
    course = str(student_info.get("course") or "").lower()

    historico = ensure_list(analysis.get("historico_profissional"))
    tecnologias = unique_list([str(t).strip() for t in ensure_list(analysis.get("tecnologias")) if str(t).strip()])
    evidencias = ensure_list(analysis.get("evidencias"))
    redes = ensure_list(analysis.get("redes_analisadas"))

    analysis["historico_profissional"] = historico
    analysis["tecnologias"] = tecnologias
    analysis["evidencias"] = evidencias
    analysis["redes_analisadas"] = redes

    insercao = 0
    if analysis.get("cargo_atual"):
        insercao += 28
    if analysis.get("empresa_atual"):
        insercao += 22
    if historico:
        insercao += min(25, 10 + len(historico) * 8)
    if analysis.get("primeiro_emprego") or analysis.get("ano_primeiro_emprego"):
        insercao += 15
    if analysis.get("regime_trabalho"):
        insercao += 10

    aderencia = 0
    tech_match = any(term in text for term in TECH_TERMS)
    course_is_tech = any(term in course for term in ["sistema", "comput", "software", "informação", "tecnologia", "dados"])
    if analysis.get("area_atuacao"):
        aderencia += 20
    if tech_match and course_is_tech:
        aderencia += 35
    elif tech_match:
        aderencia += 20
    if tecnologias:
        aderencia += min(25, 8 + len(tecnologias) * 2)
    if any(term in text for term in RESEARCH_TERMS):
        aderencia += 10
    if analysis.get("formacao") and student_info.get("course") and str(student_info.get("course")).lower()[:8] in str(analysis.get("formacao")).lower():
        aderencia += 10

    progressao = 0
    if len(historico) >= 1:
        progressao += 25
    if len(historico) >= 2:
        progressao += 20
    if any(term in text for term in LEADERSHIP_TERMS):
        progressao += 25
    if any(term in text for term in RESEARCH_TERMS):
        progressao += 15
    if "estagi" in text and ("júnior" in text or "junior" in text or "analista" in text or "desenvolvedor" in text):
        progressao += 15

    aplicacao = 0
    if tecnologias:
        aplicacao += 35
    if any(term in text for term in ["projeto", "sistema", "aplicação", "aplicacao", "carteira", "api", "banco de dados"]):
        aplicacao += 30
    if analysis.get("certificacoes"):
        aplicacao += 15
    if any(term in text for term in RESEARCH_TERMS):
        aplicacao += 20

    confidence = calculate_confidence(analysis, raw_data)
    robustez = confidence["score_confianca"]

    dimensions = {
        "insercao_profissional": _cap(insercao),
        "aderencia_formacao": _cap(aderencia),
        "progressao_trajetoria": _cap(progressao),
        "aplicacao_pratica": _cap(aplicacao),
        "robustez_evidencias": _cap(robustez),
    }

    score_final = _cap(
        dimensions["insercao_profissional"] * 0.30
        + dimensions["aderencia_formacao"] * 0.30
        + dimensions["progressao_trajetoria"] * 0.20
        + dimensions["aplicacao_pratica"] * 0.10
        + dimensions["robustez_evidencias"] * 0.10
    )

    tempo = _tempo_insercao(analysis, student_info.get("graduation_year"))

    analysis.update({
        "dimensoes_impacto": dimensions,
        "score_impacto": score_final,
        "nivel_impacto": _impact_level(score_final),
        "score_empregabilidade": dimensions["insercao_profissional"],
        "score_aderencia": dimensions["aderencia_formacao"],
        "media_score": score_final,
        **confidence,
        **tempo,
    })
    return analysis
