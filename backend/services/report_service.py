from collections import Counter, defaultdict
from statistics import mean
from typing import Any, Dict, List
from backend.services.aluno_service import list_egressos
from backend.services.insight_service import generate_report_insights
from backend.utils.normalization import ensure_list


def _content(student: Dict[str, Any]) -> Dict[str, Any]:
    return student.get("extracted_content") or {}


def _top(counter: Counter, key_name: str, limit: int = 12) -> List[Dict[str, Any]]:
    return [{key_name: name, "count": count} for name, count in counter.most_common(limit) if name]


def build_report() -> Dict[str, Any]:
    students = list_egressos()
    total = len(students)

    areas = Counter()
    empresas = Counter()
    tecnologias = Counter()
    cursos = Counter()
    anos = Counter()
    impacto_niveis = Counter()

    inserted = 0
    tempo_values = []
    impacto_scores = []
    aderencia_scores = []
    confianca_scores = []

    impacto_por_curso = defaultdict(list)
    aderencia_por_curso = defaultdict(list)

    table = []
    for student in students:
        content = _content(student)
        curso = student.get("course") or "Não informado"
        ano = str(student.get("graduation_year") or "Não informado")
        area = content.get("area_atuacao") or "Não especificada"
        empresa = content.get("empresa_atual") or ""
        nivel = content.get("nivel_impacto") or "Não classificado"

        cursos[curso] += 1
        anos[ano] += 1
        areas[area] += 1
        if empresa:
            for item in str(empresa).split("/"):
                empresas[item.strip()] += 1
        for tech in ensure_list(content.get("tecnologias")):
            tecnologias[str(tech).strip()] += 1
        impacto_niveis[nivel] += 1

        if content.get("cargo_atual") or content.get("empresa_atual"):
            inserted += 1

        if isinstance(content.get("tempo_insercao_meses"), (int, float)) and content.get("tempo_insercao_meses") >= 0:
            tempo_values.append(content.get("tempo_insercao_meses"))
        if isinstance(content.get("score_impacto"), (int, float)):
            impacto_scores.append(content.get("score_impacto"))
            impacto_por_curso[curso].append(content.get("score_impacto"))
        if isinstance(content.get("score_aderencia"), (int, float)):
            aderencia_scores.append(content.get("score_aderencia"))
            aderencia_por_curso[curso].append(content.get("score_aderencia"))
        if isinstance(content.get("score_confianca"), (int, float)):
            confianca_scores.append(content.get("score_confianca"))

        table.append({
            "id": student.get("id"),
            "nome": student.get("student_name"),
            "curso": curso,
            "ano_formacao": ano,
            "cargo": content.get("cargo_atual"),
            "empresa": content.get("empresa_atual"),
            "area": area,
            "impacto": content.get("score_impacto"),
            "nivel_impacto": nivel,
            "confianca": content.get("score_confianca"),
            "nivel_confianca": content.get("nivel_confianca"),
            "atualizado_em": student.get("updated_at") or student.get("saved_at"),
        })

    report = {
        "success": True,
        "total_egressos": total,
        "total_alunos": total,
        "inseridos_mercado": inserted,
        "mercado_trabalho": inserted,
        "percentual_insercao": round((inserted / total) * 100, 1) if total else 0,
        "impacto_medio": round(mean(impacto_scores), 1) if impacto_scores else 0,
        "aderencia_media": round(mean(aderencia_scores), 1) if aderencia_scores else 0,
        "confianca_media": round(mean(confianca_scores), 1) if confianca_scores else 0,
        "tempo_medio_insercao_meses": round(mean(tempo_values), 1) if tempo_values else None,
        "areas": _top(areas, "area"),
        "empresas": _top(empresas, "empresa", 10),
        "tecnologias": _top(tecnologias, "tecnologia", 15),
        "cursos": _top(cursos, "curso"),
        "anos": [{"ano": k, "count": v} for k, v in sorted(anos.items())],
        "impacto_niveis": [{"nivel": k, "count": v} for k, v in impacto_niveis.items()],
        "impacto_por_curso": [
            {"curso": curso, "impacto_medio": round(mean(values), 1)}
            for curso, values in impacto_por_curso.items()
        ],
        "aderencia_por_curso": [
            {"curso": curso, "aderencia_media": round(mean(values), 1)}
            for curso, values in aderencia_por_curso.items()
        ],
        "tabela": table,
    }
    report["insights"] = generate_report_insights(report)
    report["resumo_executivo"] = _executive_summary(report)
    return report


def _executive_summary(report: Dict[str, Any]) -> str:
    total = report.get("total_egressos", 0)
    if total == 0:
        return "Nenhuma análise salva até o momento. O relatório será gerado automaticamente após o salvamento dos primeiros egressos."
    return (
        f"A base atual possui {total} egresso(s) analisado(s), com {report.get('percentual_insercao', 0)}% de inserção profissional identificada. "
        f"O impacto médio é {report.get('impacto_medio', 0)}/100, a aderência média à formação é {report.get('aderencia_media', 0)}/100 "
        f"e a confiança média dos dados é {report.get('confianca_media', 0)}/100."
    )
