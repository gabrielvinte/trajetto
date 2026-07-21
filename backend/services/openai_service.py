import json
from typing import Any, Dict

from openai import OpenAI

from config import settings
from backend.schemas.analysis_schema import ANALYSIS_JSON_SCHEMA
from backend.utils.normalization import clean_dict
from backend.services.profile_extractor import montar_contexto_estruturado


def build_analysis_prompt(student_info: Dict[str, Any], contexto: Dict[str, Any]) -> str:
    return f"""
Você é um analista institucional de egressos.

Objetivo:
Avaliar, com base exclusivamente nos dados públicos fornecidos, a trajetória profissional do egresso e o possível impacto da graduação na carreira.

DADOS ACADÊMICOS INFORMADOS PELA INSTITUIÇÃO:
- Nome: {student_info.get("name")}
- E-mail: {student_info.get("email")}
- Curso: {student_info.get("course")}
- Ano de formação: {student_info.get("graduation_year")}

DADOS PÚBLICOS PRÉ-PROCESSADOS:
{json.dumps(contexto, ensure_ascii=False, indent=2)[:18000]}

INSTRUÇÕES DE ANÁLISE:
1. Use apenas os dados fornecidos. Não invente cargo, empresa, formação, certificação ou tecnologia.
2. Diferencie evidência direta de inferência.
3. Se uma informação não estiver clara, use null ou lista vazia.
4. Analise a trajetória profissional do egresso com foco institucional.
5. Identifique cargo atual, empresa atual, área de atuação, histórico profissional, formação, tecnologias, competências, projetos e sinais de progressão.
6. Avalie a aderência entre o curso informado e a trajetória pública encontrada.
7. O impacto da graduação deve ser tratado como hipótese baseada em evidências, nunca como causalidade absoluta.
8. Evidências precisam ser objetivas, citando fonte, campo e descrição.
9. Limitações devem apontar lacunas reais: ausência de dados, fonte parcial, inconsistência temporal ou baixa evidência pública.
10. O texto deve ser técnico, claro, institucional e em português do Brasil.

REGRAS PARA QUALIDADE:
- Não use frases genéricas como "a graduação contribuiu significativamente" sem evidência.
- Quando houver GitHub, use projetos, linguagens e descrições para inferir competências técnicas.
- Quando houver LinkedIn, use experiências, formação e headline para inferir trajetória.
- Se houver pouca evidência, reduza a força da conclusão.
- O campo "resumo_executivo" deve ser denso e útil para relatório institucional.
- O campo "impacto_descritivo" deve explicar por que o impacto parece baixo, moderado, relevante ou alto.
""".strip()


def _fallback_analysis(student_info: Dict[str, Any], contexto: Dict[str, Any]) -> Dict[str, Any]:
    """Análise heurística para desenvolvimento local ou ambiente sem OPENAI_API_KEY."""
    perfil = contexto.get("perfil_sintetico", {})
    experiencias = contexto.get("experiencias_normalizadas", [])
    projetos = contexto.get("projetos_normalizados", [])
    tecnologias = contexto.get("tecnologias_detectadas", [])
    evidencias_pre = contexto.get("evidencias_pre_processadas", [])
    redes = contexto.get("fontes_com_dados", [])

    cargo_atual = perfil.get("cargo_atual")
    empresa_atual = perfil.get("empresa_atual")

    return {
        "nome": perfil.get("nome") or student_info.get("name"),
        "cargo_atual": cargo_atual,
        "empresa_atual": empresa_atual,
        "localizacao": perfil.get("localizacao"),
        "area_atuacao": "Tecnologia da Informação" if tecnologias else None,
        "formacao": perfil.get("formacao_resumo") or f"{student_info.get('course') or 'Curso não informado'} - {student_info.get('graduation_year') or 'ano não informado'}",
        "formacoes_detectadas": contexto.get("formacoes_normalizadas", []),
        "historico_profissional": experiencias,
        "certificacoes": contexto.get("certificacoes_normalizadas", []),
        "tecnologias": tecnologias,
        "competencias": contexto.get("competencias_detectadas", []),
        "projetos": projetos,
        "primeiro_emprego": experiencias[-1].get("cargo") if experiencias else None,
        "ano_primeiro_emprego": None,
        "regime_trabalho": None,
        "redes_analisadas": redes,
        "aderencia_formacao": "Análise preliminar gerada sem modelo de IA. A aderência deve ser confirmada com análise semântica completa.",
        "resumo_executivo": "Análise heurística baseada em dados públicos pré-processados. Configure OPENAI_API_KEY para obter avaliação institucional completa.",
        "impacto_descritivo": "Há evidências públicas parciais. O impacto da graduação deve ser interpretado com cautela.",
        "conclusoes": "Resultado preliminar. A leitura completa depende da análise semântica com IA.",
        "insights": [
            "Foram encontrados dados públicos suficientes para uma leitura inicial." if redes else "Não foram encontradas fontes públicas úteis.",
            "Tecnologias foram detectadas nos dados públicos." if tecnologias else "Não foram detectadas tecnologias de forma consistente.",
        ],
        "sinais_progressao": [],
        "limitacoes": [
            "Análise gerada em modo heurístico.",
            "A ausência da OpenAI limita a interpretação semântica da trajetória.",
        ],
        "evidencias": [
            {
                "fonte": ev.get("fonte"),
                "campo": ev.get("campo") or ev.get("tipo"),
                "descricao": ev.get("descricao"),
            }
            for ev in evidencias_pre
        ],
    }


def analyze_with_openai(student_info: Dict[str, Any], raw_data: Dict[str, Any]) -> Dict[str, Any]:
    contexto = montar_contexto_estruturado(raw_data)

    if not settings.openai_enabled:
        return clean_dict(_fallback_analysis(student_info, contexto))

    client = OpenAI(api_key=settings.openai_api_key)

    response = client.chat.completions.create(
        model=settings.openai_model,
        messages=[
            {
                "role": "system",
                "content": (
                    "Você é um especialista em análise institucional de egressos. "
                    "Use apenas os dados fornecidos. "
                    "Não invente informações. "
                    "Responda obrigatoriamente em JSON válido no schema solicitado."
                ),
            },
            {
                "role": "user",
                "content": build_analysis_prompt(student_info, contexto),
            },
        ],
        response_format={
            "type": "json_schema",
            "json_schema": ANALYSIS_JSON_SCHEMA,
        },
    )

    message = response.choices[0].message

    if getattr(message, "refusal", None):
        raise ValueError(f"A OpenAI recusou a solicitação: {message.refusal}")

    if not message.content:
        raise ValueError("A OpenAI não retornou conteúdo.")

    try:
        return clean_dict(json.loads(message.content))
    except json.JSONDecodeError as exc:
        raise ValueError(f"A OpenAI retornou JSON inválido: {exc}") from exc