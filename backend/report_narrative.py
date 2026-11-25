"""Apresentação institucional dos fatos já conferidos, sem perguntas visíveis."""

import re
from typing import Any

from backend.utils.normalization import fold_text


def _value(content: dict[str, Any], key: str) -> str:
    return str((content.get("respostas_acompanhamento") or {}).get(key, {}).get("resposta") or "")


def _quotes(content: dict[str, Any], key: str) -> list[str]:
    evidence = (content.get("respostas_acompanhamento") or {}).get(key, {}).get("evidencias") or []
    quotes = list(dict.fromkeys(item["trecho"] for item in evidence if item.get("trecho")))
    if key in {"contribuicao_contratacao", "relacao_mudanca_formacao"}:
        return [
            quote
            for quote in quotes
            if re.search(r"curso|graduacao|diploma|formacao", fold_text(quote))
        ]
    if key == "registro_conselho":
        return [
            quote
            for quote in quotes
            if re.search(
                r"registr|inscri|conselho|\b(oab|coren|crea|crm|crp|crf|crefito|crn|crc|cref|cro|crmv|cress|cra|cau)\b",
                fold_text(quote),
            )
        ]
    return quotes


def _role(title: str, company: str, period: str = "") -> str:
    text = title or "cargo não informado"
    if company:
        text += f" em {company}"
    if period:
        text += f" ({period})"
    return text


def build_report_narratives(
    content: dict[str, Any],
    student: dict[str, Any],
    current_roles: list[dict],
    related_history: list[dict] | None = None,
    reference_note: str = "",
) -> dict[str, Any]:
    """Usa apenas resultados consolidados e registros preservados das fontes."""
    course = str(student.get("course") or content.get("curso_institucional") or "").strip()
    graduation = str(
        student.get("graduation_year") or content.get("ano_formacao_institucional") or ""
    ).strip()
    current = str(content.get("cargo_atual") or "")
    company = str(content.get("empresa_atual") or "")
    status = content.get("situacao_profissional_atual")
    activity = status == "Atuação profissional identificada"
    mode = _value(content, "modalidade_atuacao")
    mode = (
        mode if mode in {"Empregado", "Empreendedor", "Autônomo", "Múltiplas modalidades"} else ""
    )
    nature = content.get("tipo_organizacao_atual")
    nature_known = nature and nature != "Não identificada"
    relation = content.get("atuacao_atual_relacao_formacao")
    history = content.get("historico_profissional") or []
    related_history = related_history or []
    first_year = content.get("ano_primeiro_emprego_calculado")
    first_job = content.get("primeiro_emprego")
    formations = content.get("formacoes_detectadas") or []
    postgraduate = _value(content, "pos_graduacao")
    postgraduate = (
        postgraduate
        if postgraduate in {"Concluída", "Em andamento", "Concluída e em andamento"}
        else ""
    )

    if activity:
        if current_roles:
            descriptions = [
                _role(item["cargo"], item["empresa"], item["periodo"]) for item in current_roles
            ]
            insertion = (
                f"O LinkedIn registra atuação atual como {descriptions[0]}."
                if len(descriptions) == 1
                else f"O LinkedIn registra {len(descriptions)} atuações em curso: {'; '.join(descriptions)}."
            )
        else:
            matched = next(
                (
                    item
                    for item in history
                    if fold_text(item.get("cargo")) == fold_text(current)
                    and fold_text(item.get("empresa")) == fold_text(company)
                ),
                {},
            )
            insertion = f"O Lattes registra atuação atual como {_role(current, company, matched.get('periodo') or '')}."
        if mode:
            modality = {
                "Empregado": "emprego",
                "Empreendedor": "empreendedorismo",
                "Autônomo": "trabalho autônomo",
                "Múltiplas modalidades": "mais de uma modalidade de atuação",
            }[mode]
            insertion += f" A modalidade documentada é {modality}."
        if nature_known:
            insertion += f" Natureza da organização selecionada: {str(nature).lower()}."
        if content.get("regime_trabalho") in {"Tempo integral", "Tempo parcial"}:
            insertion += f" Para o cargo selecionado, o perfil informa dedicação em {content['regime_trabalho'].lower()}. Essa indicação de jornada não identifica, por si só, o regime jurídico do vínculo."
    elif _value(content, "situacao_profissional") == "Informações divergentes":
        insertion = "As fontes apresentam informações divergentes sobre a situação profissional atual; não foi possível consolidar um vínculo em curso."
    elif status == "Desemprego informado":
        insertion = "O perfil consultado contém declaração explícita de desemprego, com referência temporal registrada nas evidências."
    else:
        insertion = "Os perfis consultados não documentam atuação profissional atual com período suficiente para confirmar um vínculo em curso."
    if first_year and first_job:
        insertion += f" A experiência mais antiga identificada no histórico disponível é {first_job}, com início em {first_year}."

    if activity and relation in {"Relacionada", "Parcialmente relacionada", "Não relacionada"}:
        relation_description = {
            "Relacionada": "compatível",
            "Parcialmente relacionada": "parcialmente compatível",
            "Não relacionada": "fora da área",
        }[relation]
        comparison = f"A atuação como {_role(current, company)} foi classificada como {relation_description} com a graduação em {course or 'curso não informado'}."
        if relation == "Não relacionada":
            comparison = f"A atuação como {_role(current, company)} foi classificada como não relacionada à graduação em {course or 'curso não informado'}."
        descriptions = list(
            dict.fromkeys(
                str(item.get("descricao") or "").strip()
                for item in history
                if fold_text(item.get("cargo")) == fold_text(current)
                and fold_text(item.get("empresa")) == fold_text(company)
            )
        )
        description = next((item for item in descriptions if item), "")
        if description:
            comparison += f" Atividades descritas no perfil: {description.rstrip('.')}."
    else:
        comparison = (
            f"O cargo atual de {_role(current, company)} não traz detalhamento suficiente para classificar sua relação com a graduação{' em ' + course if course else ''}."
            if activity
            else f"A comparação com a graduação{' em ' + course if course else ''} considera o histórico documentado, pois a situação atual não foi confirmada."
        )
    previous_related = [
        item
        for item in reversed(related_history)
        if (fold_text(item["cargo"]), fold_text(item["empresa"]))
        != (fold_text(current), fold_text(company))
    ]
    if previous_related:
        comparison += (
            " A trajetória também registra "
            + "; ".join(
                _role(item["cargo"], item["empresa"], item["periodo"])
                for item in previous_related[:3]
            )
            + "."
        )
    descriptions = " ".join(item.get("descricao") or "" for item in related_history)
    technologies = [
        label
        for pattern, label in (
            (r"\bunreal engine(?: 5)?\b", "Unreal Engine"),
            (r"\bscriptcase\b", "ScriptCase"),
            (r"\bphp\b", "PHP"),
            (r"banco de questoes", "banco de questões"),
            (
                r"\b(?:chatgpt|apis de ia|inteligencia artificial)\b",
                "integração de inteligência artificial",
            ),
            (r"\bflutter\b", "Flutter"),
            (r"\b(?:mysql|sql|banco de dados)\b", "bancos de dados"),
        )
        if re.search(pattern, fold_text(descriptions))
    ]
    if technologies:
        comparison += (
            f" Os registros descrevem trabalho com {', '.join(technologies)}. "
            f"Essas atividades técnicas apresentam compatibilidade de campo profissional com {course}."
        )
    unexplained_roles = [
        item
        for item in current_roles
        if not any(
            fold_text(item["cargo"]) == fold_text(other["cargo"])
            and fold_text(item["empresa"]) == fold_text(other["empresa"])
            for other in related_history
        )
    ]
    if related_history and unexplained_roles:
        comparison += (
            " A atuação paralela como "
            + "; ".join(_role(item["cargo"], item["empresa"]) for item in unexplained_roles)
            + " não tem descrição suficiente para estabelecer a mesma compatibilidade."
        )
    contribution = _value(content, "contribuicao_contratacao")
    if contribution in {"Sim", "Não"}:
        qualification = "contribuição" if contribution == "Sim" else "ausência de contribuição"
        comparison += f" Há declaração do egresso sobre {qualification} do curso para a contratação atual: “{' '.join(_quotes(content, 'contribuicao_contratacao'))}”."

    change = _value(content, "mudanca_apos_formacao")
    if change == "Mudança documentada":
        development = f"As datas e os cargos publicados documentam mudança de atuação após a conclusão{' em ' + graduation if graduation else ''}. Os vínculos e seus períodos estão detalhados na trajetória abaixo."
        attribution = _value(content, "relacao_mudanca_formacao")
        if attribution in {"Sim", "Não"}:
            development += (
                " O perfil contém declaração explícita sobre a relação dessa mudança com a formação: “"
                + " ".join(_quotes(content, "relacao_mudanca_formacao"))
                + "”."
            )
        else:
            development += (
                " A sequência temporal não demonstra que o curso tenha provocado essa mudança."
            )
    elif change == "Informações divergentes":
        development = "Os registros apresentam divergências que impedem estabelecer uma sequência segura de mudanças de cargo, função ou setor após a graduação."
    else:
        if len(history) > 1:
            development = (
                "A cronologia publicada reúne "
                + "; ".join(
                    _role(item["cargo"], item["empresa"], item["periodo"])
                    for item in reversed(history[-3:])
                )
                + "."
            )
            if len(current_roles) > 1:
                development += " Os vínculos atuais são simultâneos e não estabelecem uma transição entre essas funções."
            development += f" As datas disponíveis não permitem situar uma mudança profissional após a conclusão{' informada para ' + graduation if graduation else ''}."
        else:
            development = "Os registros disponíveis não estabelecem uma transição de cargo, função ou setor posterior à graduação com datas suficientes."

    if formations:
        academic = (
            "Formação acadêmica posterior documentada: "
            + "; ".join(
                _role(
                    str(item.get("curso") or "Formação"),
                    str(item.get("instituicao") or ""),
                    str(item.get("periodo") or ""),
                )
                for item in formations
            )
            + "."
        )
        if postgraduate:
            academic += {
                "Concluída": " Há pós-graduação concluída nas fontes consultadas.",
                "Em andamento": " Há pós-graduação explicitamente indicada como em andamento.",
                "Concluída e em andamento": " Há pós-graduação concluída e outro estudo de pós-graduação em andamento.",
            }[postgraduate]
    elif (
        _value(content, "pos_graduacao") == "Informações divergentes"
        or _value(content, "continuidade_academica") == "Informações divergentes"
    ):
        academic = "Há informações acadêmicas divergentes; não foi possível consolidar a situação dos estudos posteriores à graduação."
    else:
        academic = "As fontes consultadas não documentam formação acadêmica posterior com instituição, período e situação suficientes. A ausência desses registros não significa ausência de estudos."

    registry = _value(content, "registro_conselho")
    if registry == "Registro identificado":
        registration = (
            "Registro profissional documentado no perfil: “"
            + "”; “".join(_quotes(content, "registro_conselho"))
            + "”. A documentação do registro não confirma sua regularidade atual."
        )
    elif registry == "Informações divergentes":
        registration = "As informações sobre registro em conselho profissional são divergentes e não permitem consolidar a inscrição."
    else:
        registration = "Não foi localizado registro explícito de inscrição em conselho profissional nas fontes coletadas. O exercício da profissão ou a graduação, isoladamente, não comprovam esse registro."

    summary = []
    if course:
        summary.append(
            f"O cadastro institucional informa graduação em {course}{', com ano de referência ' + graduation if graduation else ''}."
        )
    if first_year:
        summary.append(
            f"O histórico profissional disponível tem registros a partir de {first_year}."
        )
    if activity:
        summary.append(f"A atuação atual identificada é {_role(current, company)}.")
    else:
        summary.append(
            "A situação profissional atual não foi confirmada nas fontes."
            if status != "Desemprego informado"
            else "Há declaração de desemprego nas fontes consultadas."
        )
    if previous_related:
        summary.append(
            f"O histórico reúne outras experiências técnicas compatíveis com o campo de {course}, detalhadas abaixo."
        )
    if reference_note:
        summary.append(reference_note)
    if formations:
        summary.append(
            f"Há {len(formations)} {'formação acadêmica posterior documentada' if len(formations) == 1 else 'formações acadêmicas posteriores documentadas'}."
        )

    conclusion = (
        f"O acompanhamento registra atuação como {_role(current, company)}."
        if activity
        else insertion.split(". ")[0].rstrip(".") + "."
    )
    if activity and relation in {"Relacionada", "Parcialmente relacionada", "Não relacionada"}:
        conclusion += (
            f" A relação dessa atuação com a graduação foi classificada como {relation.lower()}."
        )
    if technologies:
        conclusion += f" O histórico também documenta atividades com {', '.join(technologies[:4])}, compatíveis com o campo da graduação."
    if postgraduate:
        conclusion += (
            f" A pós-graduação documentada está {postgraduate.lower()}."
            if postgraduate != "Concluída e em andamento"
            else " Há pós-graduação concluída e em andamento."
        )
    elif formations:
        conclusion += " Há continuidade acadêmica documentada após a formação."
    if reference_note:
        conclusion += " A divergência entre os anos de formação precisa ser resolvida antes de concluir sobre resultados posteriores à graduação."
    if contribution not in {"Sim", "Não"}:
        conclusion += " A compatibilidade das atividades não comprova que o curso causou a contratação ou as mudanças profissionais."

    return {
        "resumo_trajetoria": " ".join(summary),
        "insercao_profissional": insertion,
        "relacao_graduacao_mercado": comparison,
        "desenvolvimento_profissional": development,
        "continuidade_formativa": academic,
        "registro_profissional": registration,
        "modalidade_profissional": mode,
        "situacao_pos_graduacao": postgraduate,
        "conclusao_institucional": conclusion,
    }
