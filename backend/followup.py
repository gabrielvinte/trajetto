"""Respostas de acompanhamento com referências verificáveis aos dados coletados.

O modelo interpreta os perfis; o servidor confere referências e aplica critérios
conservadores. Uma referência válida comprova a origem, não a verdade do perfil.
"""

import json
import re
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit

from backend.google_research import ORGANIZATION_QUESTION, SOURCE, public_source_url
from backend.report_narrative import build_report_narratives
from backend.utils.linkedin import current_positions, merge_certification_titles
from backend.utils.normalization import fold_text, normalize_text

UNKNOWN = "Não identificado"
CONFLICT = "Informações divergentes"
QUESTIONS = {
    "situacao_profissional": (
        "Qual situação profissional está documentada no perfil?",
        ["Atuação profissional identificada", "Desemprego informado"],
    ),
    "modalidade_atuacao": (
        "Há emprego, empreendedorismo ou atuação autônoma documentados atualmente?",
        ["Empregado", "Empreendedor", "Autônomo", "Múltiplas modalidades"],
    ),
    "tipo_organizacao": (
        "Qual é o tipo da organização da atuação atual?",
        [
            "Pública",
            "Privada",
            "Capital misto",
            "ONG",
            "Sindicato",
            "Cooperativa",
            "Fundação",
            "Outro",
        ],
    ),
    "atua_area_formacao": (
        "A atuação atual é compatível com a graduação informada no CEST?",
        ["Relacionada", "Parcialmente relacionada", "Não relacionada"],
    ),
    "contribuicao_contratacao": (
        "Há declaração explícita de que o curso contribuiu para a contratação atual?",
        ["Sim", "Não"],
    ),
    "mudanca_apos_formacao": (
        "Há mudança de cargo, função ou setor documentada após a conclusão do curso?",
        ["Mudança documentada"],
    ),
    "relacao_mudanca_formacao": (
        "Há declaração explícita relacionando essa mudança à conclusão do curso?",
        ["Sim", "Não"],
    ),
    "pos_graduacao": (
        "Qual situação de pós-graduação posterior à formação está documentada?",
        ["Concluída", "Em andamento", "Concluída e em andamento"],
    ),
    "continuidade_academica": (
        "Há estudos acadêmicos posteriores à graduação de referência?",
        ["Estudos posteriores identificados"],
    ),
    "registro_conselho": (
        "Há registro em conselho profissional explicitamente documentado?",
        ["Registro identificado"],
    ),
}

EVIDENCE_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "fonte": {"type": "string", "enum": ["LinkedIn", "Lattes", "ORCID", SOURCE]},
        "campo": {"type": "string", "maxLength": 500, "pattern": "^/"},
        "trecho": {"type": "string", "minLength": 1, "maxLength": 5000},
    },
    "required": ["fonte", "campo", "trecho"],
}
FOLLOWUP_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        key: {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "resposta": {"type": "string", "enum": [*values, UNKNOWN, CONFLICT]},
                "evidencias": {"type": "array", "maxItems": 8, "items": EVIDENCE_SCHEMA},
            },
            "required": ["resposta", "evidencias"],
        }
        for key, (_, values) in QUESTIONS.items()
    },
    "required": list(QUESTIONS),
}


def empty_answers() -> dict[str, Any]:
    return {key: {"resposta": UNKNOWN, "evidencias": []} for key in QUESTIONS}


def _scalar(value: Any) -> str | None:
    if isinstance(value, str):
        return normalize_text(value)
    if isinstance(value, (bool, int, float)):
        return json.dumps(value, ensure_ascii=False)
    return None


def _resolve(data: Any, pointer: str) -> Any:
    if not isinstance(pointer, str) or not pointer.startswith("/") or len(pointer) > 500:
        return None
    for part in pointer[1:].split("/"):
        if re.search(r"~(?![01])", part):
            return None
        part = part.replace("~1", "/").replace("~0", "~")
        if part.startswith("_"):
            return None
        if isinstance(data, dict):
            data = data.get(part)
        elif isinstance(data, list) and re.fullmatch(r"0|[1-9][0-9]*", part):
            index = int(part)
            data = data[index] if index < len(data) else None
        else:
            return None
    return data


def _walk(data: Any, path: str = ""):
    if isinstance(data, dict):
        yield path, data
        for key, value in data.items():
            if not key.startswith("_"):
                escaped = key.replace("~", "~0").replace("/", "~1")
                yield from _walk(value, f"{path}/{escaped}")
    elif isinstance(data, list):
        for index, value in enumerate(data):
            yield from _walk(value, f"{path}/{index}")


def _professional_records(profile: Any):
    for path, record in _walk(profile):
        if re.search(
            r"/(?:fullPositions|positions?|experiences?|currentPositions)(?:/(?:items/|elements/|data/)?[0-9]+)?$",
            path,
        ):
            if any(
                isinstance(record.get(key), str) and normalize_text(record[key])
                for key in ("title", "positionTitle")
            ):
                yield path, record


def _active_evidence(sources: dict[str, Any]) -> tuple[list[str], list[dict]]:
    roots, evidence = [], []
    for path, record in _professional_records(sources.get("LinkedIn")):
        section = "currentPositions" if "/currentPositions/" in path else "fullPositions"
        if not current_positions({section: [record]}):
            continue
        roots.append(path + "/")
        record_evidence = []
        for child_path, child in _walk(record, path):
            for key, value in child.items():
                scalar = _scalar(value)
                # Logos, identificadores e estatísticas não explicam a atuação.
                meaningful = re.search(
                    r"/(?:title|positionTitle|companyName|company/name|description|employmentType|"
                    r"organizationType|isCurrent|present|start/year|start/month|startDate/year|"
                    r"startDate/month|durationParsed/start/year|durationParsed/start/month)$",
                    f"{child_path}/{key}",
                )
                if scalar and meaningful and scalar != "0":
                    escaped = key.replace("~", "~0").replace("/", "~1")
                    record_evidence.append(
                        {"fonte": "LinkedIn", "campo": f"{child_path}/{escaped}", "trecho": scalar}
                    )
        priorities = {
            "title": 0,
            "positionTitle": 0,
            "companyName": 1,
            "name": 1,
            "isCurrent": 2,
            "present": 2,
            "year": 3,
            "month": 4,
        }
        evidence.extend(
            sorted(
                record_evidence,
                key=lambda item: priorities.get(item["campo"].rsplit("/", 1)[-1], 5),
            )
        )
    return roots, evidence


def _technology_relation(course: str, evidence: list[dict]) -> bool:
    """Compatibilidade de área exige curso e atividade explicitamente de computação."""
    if not re.search(
        r"sistemas de informacao|ciencia da computacao|engenharia (?:de software|da computacao)|"
        r"analise e desenvolvimento de sistemas|redes de computadores|tecnologia da informacao",
        fold_text(course),
    ):
        return False
    return any(
        re.search(r"/(?:title|positionTitle|description)$", item["campo"])
        and not re.search(r"\b(?:nao|sem)\b", fold_text(item["trecho"]))
        and re.search(
            r"informatica|desenvolvimento de (?:software|sistemas)|desenvolvedor de (?:software|sistemas)|"
            r"analista de sistemas|engenheir[oa] de software|administrador de redes|"
            r"programacao|banco de dados|\b(?:php|scriptcase|flutter|unreal engine)\b",
            fold_text(item["trecho"]),
        )
        for item in evidence
    )


def _reference_education(
    sources: dict[str, Any], student: dict, year: int | None
) -> tuple[str, list[dict]]:
    """Expõe divergências da graduação de referência, sem substituir o cadastro."""
    if not year:
        return "", []
    course = fold_text(student.get("course"))
    for path, record in _walk(sources.get("LinkedIn")):
        if not re.search(r"/educations?/(?:items/|elements/|data/)?[0-9]+$", path):
            continue
        school = str(record.get("schoolName") or "")
        topic = fold_text(record.get("fieldOfStudy"))
        if (
            not re.search(r"\bcest\b|santa terezinha", fold_text(school))
            or not course
            or topic != course
        ):
            continue
        end = record.get("end") or record.get("endDate") or {}
        end_year = end.get("year") if isinstance(end, dict) else None
        if not re.fullmatch(r"(?:19|20)\d{2}", str(end_year)) or int(end_year) == year:
            continue
        note = (
            f"O cadastro informa {year} como ano de formação, mas o LinkedIn registra "
            f"término em {end_year} para {record.get('fieldOfStudy', '').strip()} no {school}. "
            "A data de conclusão precisa ser conferida; o relatório usa o ano do cadastro como referência."
        )
        citations = [
            {"fonte": "LinkedIn", "campo": f"{path}/{key}", "trecho": str(record[key])}
            for key in ("fieldOfStudy", "schoolName")
            if record.get(key)
        ]
        end_key = "end" if record.get("end") else "endDate"
        citations.append(
            {"fonte": "LinkedIn", "campo": f"{path}/{end_key}/year", "trecho": str(end_year)}
        )
        return note, _checked_evidence(citations, sources)
    return "", []


def _source_history(sources: dict[str, Any]) -> tuple[list[dict], int | None, str]:
    history = []
    for path, record in _professional_records(sources.get("LinkedIn")):
        parsed = record.get("durationParsed")
        parsed = parsed if isinstance(parsed, dict) else {}
        start = record.get("start") or record.get("startDate") or parsed.get("start")
        end = record.get("end") or record.get("endDate") or parsed.get("end")

        def date(value):
            if not isinstance(value, dict) or not re.fullmatch(
                r"(?:19|20)\d{2}", str(value.get("year"))
            ):
                return "", 0
            year = int(value["year"])
            month = str(value.get("month") or "")
            label = (
                f"{int(month):02d}/{year}"
                if month.isascii() and month.isdigit() and 1 <= int(month) <= 12
                else str(year)
            )
            return label, year

        start_label, start_year = date(start)
        start_month = start.get("month") if isinstance(start, dict) else 0
        start_month = (
            int(start_month) if str(start_month).isdigit() and 1 <= int(start_month) <= 12 else 0
        )
        end_label, _ = date(end)
        section = "currentPositions" if "/currentPositions/" in path else "fullPositions"
        active = bool(current_positions({section: [record]}))
        period = (
            f"{start_label or 'Início não informado'} até o presente"
            if active
            else (
                f"{start_label or 'Início não informado'} a {end_label}"
                if end_label
                else f"Início em {start_label}; término não informado"
                if start_label
                else "Período não informado"
            )
        )
        company = record.get("companyName") or record.get("company") or ""
        if isinstance(company, dict):
            company = company.get("name") or company.get("companyName") or ""
        title = record.get("title") or record.get("positionTitle")
        history.append(
            (
                (start_year, start_month),
                {
                    "cargo": normalize_text(title) or "",
                    "empresa": normalize_text(company) or "",
                    "periodo": period,
                    "duracao_aproximada": "",
                    "descricao": normalize_text(record.get("description")) or "",
                },
            )
        )
    # O Lattes pode complementar a trajetória sem substituir vínculos do LinkedIn.
    for path, record in _walk(sources.get("Lattes")):
        if not re.search(r"/atuacao_profissional/[0-9]+$", path):
            continue
        title = record.get("cargo_funcao") or record.get("enquadramento") or record.get("vinculo")
        if not isinstance(title, str) or not title.strip():
            continue
        year = str(record.get("ano_inicio") or "")
        start_year = int(year) if re.fullmatch(r"(?:19|20)\d{2}", year) else 0
        end = str(record.get("ano_fim") or "")
        period = record.get("periodo") or (
            f"{year} a {end}" if year and end else "Período não informado"
        )
        history.append(
            (
                (start_year, 0),
                {
                    "cargo": normalize_text(title) or "",
                    "empresa": normalize_text(
                        record.get("instituicao_nome") or record.get("instituicao")
                    )
                    or "",
                    "periodo": normalize_text(period) or "",
                    "duracao_aproximada": "",
                    "descricao": "",
                },
            )
        )
    first = min(
        (item for item in history if 0 < item[0][0] <= datetime.now(UTC).year),
        key=lambda item: item[0],
        default=None,
    )
    unique = []
    for _, item in sorted(history, key=lambda item: item[0], reverse=True):
        if item not in unique:
            unique.append(item)
    return unique[:15], first[0][0] if first else None, first[1]["cargo"] if first else ""


_EDUCATION_SECTIONS = "educations?|formacao_academica"
_EDUCATION_DEGREE = r"/(?:degreeName|degree|tipo|curso|title)$"
_EDUCATION_SCHOOL = r"/(?:schoolName|school/name|nome_instituicao|instituicao)$"
_EDUCATION_START = r"/(?:start/year|startDate/year|ano_inicio)$"
_EDUCATION_END = r"/(?:end/year|endDate/year|ano_conclusao)$"
_IN_PROGRESS = r"\b(em andamento|cursando|atual|presente|present)\b"
_EDUCATION_FIELDS = re.compile(
    r"/(?:degreeName|degree|fieldOfStudy|tipo|curso|title|schoolName|school/name|"
    r"nome_instituicao|instituicao|start/year|startDate/year|end/year|endDate/year|"
    r"ano_inicio|ano_conclusao|periodo|period|status|isCurrent|present)$",
    re.I,
)


def _academic_evidence(sources: dict[str, Any], graduation_year: int | None) -> list[list[dict]]:
    groups = []
    for source in ("LinkedIn", "Lattes"):
        for path, record in _walk(sources.get(source)):
            if not re.search(
                rf"/(?:{_EDUCATION_SECTIONS})/(?:items/|elements/|data/)?[0-9]+$", path, re.I
            ):
                continue
            evidence = []
            for child_path, child in _walk(record, path):
                for key, value in child.items():
                    pointer = f"{child_path}/{key.replace('~', '~0').replace('/', '~1')}"
                    if _EDUCATION_FIELDS.search(pointer) and (text := _scalar(value)):
                        evidence.append({"fonte": source, "campo": pointer, "trecho": text})
            if not _postgraduate_states(evidence, graduation_year, include_graduation=True):
                continue
            # A graduação de referência pode aparecer com anos divergentes nas duas fontes.
            # Curso de graduação no CEST iniciado até o ano de referência não comprova nova formação.
            school = " ".join(
                fold_text(item["trecho"])
                for item in evidence
                if re.search(_EDUCATION_SCHOOL, item["campo"], re.I)
            )
            starts = _years_in(evidence, r"/(start|startDate|ano_inicio)(/|$)")
            if (
                not _postgraduate_states(evidence, graduation_year)
                and re.search(r"\bcest\b|santa terezinha", school)
                and (not starts or min(starts) <= graduation_year)
            ):
                continue
            groups.append(evidence)
    return groups


def _academic_citations(group: list[dict], state: str) -> list[dict]:
    if not group:
        return []
    date_pattern = _EDUCATION_END if state == "Concluída" else _EDUCATION_START
    required = [
        next((item for item in group if re.search(pattern, item["campo"], re.I)), None)
        for pattern in (_EDUCATION_DEGREE, _EDUCATION_SCHOOL, date_pattern)
    ]
    if state == "Em andamento":
        required.append(next((item for item in group if _education_is_current(item)), None))
    return [item for item in required if item]


def _source_education(evidence: list[dict]) -> list[dict]:
    formations = {}
    for items in _record_groups(evidence, _EDUCATION_SECTIONS):

        def field(pattern):
            return next(
                (item["trecho"] for item in items if re.search(pattern, item["campo"], re.I)), ""
            )

        degree = field(_EDUCATION_DEGREE)
        field_of_study = field(r"/fieldOfStudy$")
        start = field(_EDUCATION_START)
        end = field(_EDUCATION_END)
        dates = [value for value in (start, end) if re.fullmatch(r"(?:19|20)\d{2}", value)]
        period = field(r"/(periodo|period)$") or " a ".join(dates)
        if (
            len(dates) == 1
            and dates[0] == start
            and any(_education_is_current(item) for item in items)
        ):
            period = f"Desde {start} (em andamento)"
        topic = fold_text(field_of_study or degree).strip(" .")
        topic = re.sub(r"^(especializacao|mestrado|doutorado|mba|graduacao) em ", "", topic)
        same_course = bool(field_of_study or topic != fold_text(degree).strip(" ."))
        school = field(_EDUCATION_SCHOOL)
        formation = {
            "curso": degree or field_of_study,
            "instituicao": school,
            "periodo": period,
            "descricao": field(r"/(fieldOfStudy|descricao)$"),
        }
        key = (topic, period, fold_text(school))
        if same_course and len(dates) == 2:
            # As fontes podem grafar a mesma instituição de formas distintas. Os
            # nomes publicados são mantidos quando curso e período coincidem.
            key = (topic, period, "")
        previous = formations.setdefault(key, formation)
        if school and fold_text(school) not in {
            fold_text(label) for label in previous["instituicao"].split(" / ")
        }:
            previous["instituicao"] = " / ".join(filter(None, (previous["instituicao"], school)))
    return list(formations.values())


def _checked_evidence(items: Any, sources: dict[str, Any], question: str = "") -> list[dict]:
    valid = []
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict) or item.get("fonte") not in {
            "LinkedIn",
            "Lattes",
            "ORCID",
            SOURCE,
        }:
            continue
        field = item.get("campo")
        if isinstance(field, str) and re.search(
            r"/(?:companyId|companyLogo|companyURL|companyUsername|companyIndustry|"
            r"companyStaffCountRange|logo|logoURL|profilePicture|connectionsCount|followerCount)(?:/|$)",
            field,
            re.I,
        ):
            continue
        web = {}
        if item["fonte"] == SOURCE:
            match = (
                re.fullmatch(r"(/resultados/(?:0|[1-9]\d?))/trecho", field or "")
                if isinstance(field, str)
                else None
            )
            research = sources.get(SOURCE)
            entry = _resolve(research, match[1]) if match else None
            consulted = research.get("consultadas") if isinstance(research, dict) else None
            if (
                not isinstance(entry, dict)
                or not question
                or entry.get("pergunta") != question
                or not isinstance(consulted, list)
                or question not in consulted
            ):
                continue
            url = public_source_url(entry.get("url"))
            if not url:
                continue
            web = {
                "url": url,
                "rotulo": normalize_text(entry.get("titulo")) or "Fonte encontrada no Google",
            }
        actual = _scalar(_resolve(sources.get(item["fonte"]), field))
        # O valor inteiro evita retirar uma negação ou qualificação do contexto.
        if actual and len(actual) <= 5000 and actual == normalize_text(item.get("trecho")):
            citation = {"fonte": item["fonte"], "campo": field, "trecho": actual, **web}
            if citation not in valid:
                valid.append(citation)
    return valid[:8]


def _supports_google_organization(item: dict, company: str, answer: str) -> bool:
    def terms(value):
        return " ".join(re.findall(r"[a-z0-9]+", fold_text(value)))

    identity = terms(company)
    published = terms(f"{item.get('rotulo', '')} {item['trecho']}")
    if not identity or f" {identity} " not in f" {published} ":
        return False
    text = terms(item["trecho"])
    label = fold_text(answer)
    if label == "privada" and re.search(r"\bsem (?:um )?acionista controlador\b", text):
        return bool(re.search(r"\b(b3|novo mercado|bolsa de valores)\b", text))
    descriptors = {
        "privada": r"(?:empresa|companhia|organizacao|instituicao) privada|controle privado",
        "publica": r"(?:empresa|companhia|organizacao|instituicao) publica|controle estatal",
        "capital misto": r"sociedade de economia mista|empresa de capital misto",
        "ong": r"organizacao nao governamental|ong",
        "sindicato": r"sindicato",
        "cooperativa": r"cooperativa",
        "fundacao": r"fundacao",
    }
    pattern = descriptors.get(label)
    return bool(
        pattern
        and re.search(
            rf"\b(?:e|constitui|classificada como|natureza juridica) (?:uma? )?(?:{pattern})\b",
            text,
        )
    )


def _record_groups(evidence: list[dict], sections: str) -> list[list[dict]]:
    groups = {}
    for item in evidence:
        match = re.search(
            rf"/({sections})/(?:items/|elements/|data/)?[0-9]+(?=/)", item["campo"], re.I
        )
        if match:
            groups.setdefault((item["fonte"], item["campo"][: match.end()]), []).append(item)
    return list(groups.values())


def _years_in(items: list[dict], fields: str) -> list[int]:
    return [
        int(year)
        for item in items
        if re.search(fields, item["campo"], re.I)
        for year in re.findall(r"\b(?:19|20)\d{2}\b", item["trecho"])
    ]


def _education_is_current(item: dict) -> bool:
    return bool(
        re.search(
            r"/(?:status|degree|degreeName|tipo|title|periodo|period|ano_conclusao)$",
            item["campo"],
            re.I,
        )
        and re.search(_IN_PROGRESS, fold_text(item["trecho"]))
        or re.search(r"/(?:present|isCurrent)$", item["campo"], re.I)
        and item["trecho"] == "true"
    )


def _postgraduate_states(
    evidence: list[dict], graduation_year: int | None, *, include_graduation: bool = False
) -> set[str]:
    states = set()
    if not graduation_year:
        return states
    for items in _record_groups(evidence, _EDUCATION_SECTIONS):
        text = fold_text(" ".join(item["trecho"] for item in items))
        academic = r"especializa|mestrado|doutorado|mba|master|doctor|pos.gradu"
        if include_graduation:
            academic += r"|graduacao|bacharel|licenciatura|tecnologo|bachelor"
        if not any(
            re.search(_EDUCATION_DEGREE, item["campo"], re.I)
            and re.search(academic, fold_text(item["trecho"]))
            for item in items
        ):
            continue
        if re.search(
            r"cancelad|abandonad|trancad|nao conclui|incomplet|withdrawn|dropped|curso livre|curso de extensao|workshop",
            text,
        ):
            continue
        if not any(re.search(r"school|institu|university", item["campo"], re.I) for item in items):
            continue
        starts = _years_in(items, r"/(start|startDate|ano_inicio|anoInicio)(/|$)")
        ends = _years_in(items, r"/(end|endDate|ano_conclusao|anoConclusao)(/|$)")
        now = datetime.now(UTC).year
        # Um término futuro é previsão; ano corrente sem mês não comprova conclusão.
        if ends and graduation_year < max(ends) < now and (not starts or min(starts) <= max(ends)):
            states.add("Concluída")
        present = any(_education_is_current(item) for item in items)
        if present and starts and min(starts) >= graduation_year and min(starts) <= now:
            # Não aceita um vínculo explicitamente encerrado junto com um marcador atual.
            if not ends or max(ends) >= now:
                states.add("Em andamento")
    return states


def _documented_change(evidence: list[dict], graduation_year: int | None) -> bool:
    if not graduation_year:
        return False
    roles = []
    for items in _record_groups(
        evidence, "fullPositions|positions?|experiences?|atuacao_profissional|currentPositions"
    ):
        titles = [
            fold_text(item["trecho"])
            for item in items
            if re.search(
                r"/(title|positionTitle|cargo|funcao|cargo_funcao|enquadramento)$",
                item["campo"],
                re.I,
            )
        ]
        starts = _years_in(items, r"/(start|startDate|ano_inicio|anoInicio)(/|$)")
        ends = _years_in(items, r"/(end|endDate|ano_fim|anoFim)(/|$)")
        if titles and starts:
            roles.append((titles[0], min(starts), max(ends) if ends else None))
    now = datetime.now(UTC).year
    return any(
        before != after
        and end is not None
        and first <= end < second
        and graduation_year < second <= now
        for before, first, end in roles
        for after, second, _ in roles
    )


def _current_lattes_items(evidence: list[dict]) -> list[dict]:
    valid = []
    for items in _record_groups(
        [item for item in evidence if item["fonte"] == "Lattes"], "atuacao_profissional"
    ):
        has_role = any(
            re.search(r"/(cargo_funcao|enquadramento|vinculo|atividades)(/|$)", item["campo"])
            for item in items
        )
        present = any(
            re.search(r"/(ano_fim|periodo)$", item["campo"])
            and re.search(r"\b(atual|presente)\b", fold_text(item["trecho"]))
            for item in items
        )
        ends = _years_in(items, r"/ano_fim$")
        if has_role and present and not ends:
            valid.extend(items)
    return valid


def _supported(
    key: str,
    answer: str,
    evidence: list[dict],
    active_roots: list[str],
    graduation_year: int | None,
    course: str,
) -> bool:
    text = fold_text(" ".join(item["trecho"] for item in evidence))
    active = any(
        item["fonte"] == "LinkedIn" and any(item["campo"].startswith(root) for root in active_roots)
        for item in evidence
    )
    lattes_items = _current_lattes_items(evidence)
    lattes_current = bool(lattes_items)
    if key == "situacao_profissional":
        if answer == "Atuação profissional identificada":
            return active or lattes_current
        return bool(
            re.search(r"\bdesempregad[oa]\b", text)
            and re.search(rf"\b(atualmente|atual|{datetime.now(UTC).year})\b", text)
        )
    if key in {"modalidade_atuacao", "tipo_organizacao", "atua_area_formacao"}:
        if not (active or lattes_current):
            return False
    if key == "modalidade_atuacao":
        text = fold_text(
            " ".join(
                item["trecho"]
                for item in evidence
                if item in lattes_items
                or (
                    item["fonte"] == "LinkedIn"
                    and any(item["campo"].startswith(root) for root in active_roots)
                )
            )
        )
        employed = bool(
            re.search(r"\b(clt|empregado|empregada|servidor|servidora|employee)\b", text)
        )
        owner = bool(
            re.search(
                r"\b(fundador|fundadora|cofundador|cofundadora|founder|owner|socio|socia|proprietario|proprietaria|empresario|empresaria)\b",
                text,
            )
        )
        autonomous = bool(
            re.search(r"\b(autonomo|autonoma|freelancer|freelance|self.employed)\b", text)
        )
        return {
            "Empregado": employed,
            "Empreendedor": owner,
            "Autônomo": autonomous,
            "Múltiplas modalidades": sum([employed, owner, autonomous]) >= 2,
        }.get(answer, False)
    if key == "tipo_organizacao":
        # Nome da empresa ou do hospital não comprova natureza jurídica.
        descriptors = [
            item
            for item in evidence
            if (
                item in lattes_items
                or (
                    item["fonte"] == "LinkedIn"
                    and any(item["campo"].startswith(root) for root in active_roots)
                )
            )
            and not re.search(
                r"/(companyname|company/name|title|positiontitle)$", fold_text(item["campo"])
            )
        ]
        label = fold_text(answer)
        return any(
            fold_text(item["trecho"]) == label
            or (
                re.search(
                    rf"\b(organizacao|instituicao|empresa|entidade|natureza)\s+(?:e\s+)?{re.escape(label)}\b",
                    fold_text(item["trecho"]),
                )
                and not re.search(r"\bnao\b", fold_text(item["trecho"]))
            )
            for item in descriptors
        )
    if key == "atua_area_formacao":
        generic = {
            "analista",
            "assistente",
            "diretor",
            "gerente",
            "coordenador",
            "ceo",
            "socio",
            "fundador",
        }
        return any(
            (
                re.search(
                    r"/(title|positionTitle|cargo|funcao|cargo_funcao|enquadramento)$",
                    item["campo"],
                    re.I,
                )
                and fold_text(item["trecho"]) not in generic
            )
            or re.search(r"/(description|descricao|atividades)$", item["campo"], re.I)
            for item in evidence
            if item in lattes_items
            or (
                item["fonte"] == "LinkedIn"
                and any(item["campo"].startswith(root) for root in active_roots)
            )
        )
    if key in {"contribuicao_contratacao", "relacao_mudanca_formacao"}:
        # Datas e afinidade com a profissão não demonstram contribuição do curso.
        action = (
            r"contrat|admiss"
            if key == "contribuicao_contratacao"
            else r"promov|promoc|mudanca|cargo|funcao|setor"
        )
        statements = [
            fold_text(item["trecho"])
            for item in evidence
            if re.search(action, fold_text(item["trecho"]))
            and re.search(r"curso|graduacao|diploma|formacao", fold_text(item["trecho"]))
            and re.search(
                r"contribui|gracas|devido|possibilit|permitiu|determinante|nao teve relacao",
                fold_text(item["trecho"]),
            )
            and (
                "cest" in fold_text(item["trecho"])
                or (course and fold_text(course) in fold_text(item["trecho"]))
            )
        ]
        if not statements:
            return False
        if key == "contribuicao_contratacao" and not any(
            "atual" in statement
            or any(
                item["fonte"] == "LinkedIn"
                and any(item["campo"].startswith(root) for root in active_roots)
                and fold_text(item["trecho"]) == statement
                for item in evidence
            )
            for statement in statements
        ):
            return False
        negative = any(
            re.search(r"\bnao\b|\bsem contribuicao\b", statement) for statement in statements
        )
        return (answer == "Não") == negative
    if key == "mudanca_apos_formacao":
        return _documented_change(evidence, graduation_year)
    if key == "pos_graduacao":
        states = _postgraduate_states(evidence, graduation_year)
        if answer == "Concluída e em andamento":
            return states == {"Concluída", "Em andamento"}
        return answer in states
    if key == "continuidade_academica":
        return bool(_postgraduate_states(evidence, graduation_year, include_graduation=True))
    if key == "registro_conselho":
        councils = r"oab|coren|crea|crm|crp|crf|crefito|crn|crc|cref|cro|crmv|cress|cra|cau"
        states = r"ac|al|ap|am|ba|ce|df|es|go|ma|mt|ms|mg|pa|pb|pr|pe|pi|rj|rn|rs|ro|rr|sc|sp|se|to"
        return any(
            (
                re.search(
                    rf"\b(?:{councils})(?:[-/ ](?:{states}))?\s*(?:n[ºo.]?\s*)?[-/: ]?\s*\d{{3,}}\b",
                    fold_text(item["trecho"]),
                )
                or re.search(
                    rf"\b(registro|inscricao)\s+(?:profissional\s+)?(?:(?:no|na|em)\s+)?(?:{councils}|conselho regional|conselho federal)\b",
                    fold_text(item["trecho"]),
                )
            )
            and not re.search(
                r"\bnao\b|\bsem registro\b|\bevento\b|\bpalestra\b", fold_text(item["trecho"])
            )
            for item in evidence
        )
    return True


def _source_url(source: str, student: dict[str, Any]) -> str:
    raw = str((student.get("network_urls") or {}).get(source) or "")
    domains = {
        "LinkedIn": {"linkedin.com", "www.linkedin.com", "br.linkedin.com"},
        "Lattes": {"lattes.cnpq.br"},
        "ORCID": {"orcid.org", "www.orcid.org"},
    }
    if source == "Lattes" and re.fullmatch(r"[0-9]{16}", raw):
        return f"https://lattes.cnpq.br/{raw}"
    if source == "LinkedIn" and re.fullmatch(r"[A-Za-z0-9_-]{1,100}", raw):
        return f"https://www.linkedin.com/in/{raw}"
    try:
        parsed = urlsplit(raw)
        if (
            parsed.scheme in {"http", "https"}
            and parsed.hostname in domains.get(source, set())
            and not parsed.username
            and not parsed.password
        ):
            return raw
    except ValueError:
        pass
    return ""


def evidence_label(path: str) -> str:
    key = path.rsplit("/", 1)[-1]
    if key in {"year", "month", "day"}:
        unit = {"year": "Ano", "month": "Mês", "day": "Dia"}[key]
        if re.search(r"/(start|startDate)/", path):
            return f"{unit} de início"
        if re.search(r"/(end|endDate)/", path):
            return f"{unit} de término"
    return {
        "title": "Cargo ou título informado",
        "positionTitle": "Cargo",
        "companyName": "Organização",
        "isCurrent": "Atuação em curso",
        "present": "Em curso",
        "employmentType": "Modalidade de atuação",
        "organizationType": "Natureza da organização",
        "tipo": "Tipo de formação ou vínculo",
        "nome_instituicao": "Instituição",
        "schoolName": "Instituição",
        "degreeName": "Titulação",
        "degree": "Titulação",
        "fieldOfStudy": "Área de formação",
        "ano_inicio": "Ano de início",
        "ano_conclusao": "Conclusão informada",
        "ano_fim": "Término informado",
        "summary": "Resumo do perfil",
        "description": "Descrição",
        "descricao": "Descrição",
        "cargo_funcao": "Cargo ou função",
        "instituicao_nome": "Organização",
        "vinculo": "Vínculo",
        "periodo": "Período",
        "name": "Nome informado na fonte",
    }.get(key, "Campo publicado no perfil")


def ground_followup(
    content: dict[str, Any], sources: dict[str, Any], student: dict[str, Any]
) -> dict[str, Any]:
    candidates = content.get("respostas_acompanhamento") or {}
    active_roots, active_evidence = _active_evidence(sources)
    roles = current_positions(sources.get("LinkedIn"))
    selected = next(
        (
            role
            for role in roles
            if fold_text(role["cargo"]) == fold_text(content.get("cargo_atual"))
            and fold_text(role["empresa"]) == fold_text(content.get("empresa_atual"))
        ),
        roles[0] if roles else None,
    )
    organization_roots = []
    if selected:
        for root in active_roots:
            record = _resolve(sources.get("LinkedIn"), root.rstrip("/"))
            section = "currentPositions" if "/currentPositions/" in root else "fullPositions"
            matching = current_positions({section: [record]})
            if any(
                role["cargo"] == selected["cargo"] and role["empresa"] == selected["empresa"]
                for role in matching
            ):
                organization_roots.append(root)
    year_match = re.fullmatch(r"(?:19|20)\d{2}", str(student.get("graduation_year") or ""))
    year = int(year_match[0]) if year_match else None
    reference_note, reference_citations = _reference_education(sources, student, year)
    selected_evidence = [
        item
        for item in active_evidence
        if any(item["campo"].startswith(root) for root in organization_roots)
    ]
    academic_groups = _academic_evidence(sources, year)
    postgraduate_evidence = {}
    for group in academic_groups:
        for state in _postgraduate_states(group, year):
            postgraduate_evidence.setdefault(state, group)
    answers = {}
    for key, (question, values) in QUESTIONS.items():
        candidate = candidates.get(key) or {}
        response = candidate.get("resposta", UNKNOWN)
        evidence = _checked_evidence(candidate.get("evidencias"), sources, key)
        if response != CONFLICT:
            if key == "pos_graduacao" and postgraduate_evidence:
                completed = postgraduate_evidence.get("Concluída", [])
                ongoing = postgraduate_evidence.get("Em andamento", [])
                response = (
                    "Concluída e em andamento"
                    if completed and ongoing
                    else "Concluída"
                    if completed
                    else "Em andamento"
                )
                evidence = _checked_evidence(
                    [
                        *_academic_citations(completed, "Concluída"),
                        *_academic_citations(ongoing, "Em andamento"),
                    ]
                    if completed and ongoing
                    else completed or ongoing,
                    sources,
                )
            elif key == "continuidade_academica" and academic_groups:
                response = "Estudos posteriores identificados"
                evidence = _checked_evidence(academic_groups[0], sources)
        if key == "situacao_profissional" and active_evidence and response != CONFLICT:
            if (
                response == "Desemprego informado"
                and evidence
                and _supported(key, response, evidence, active_roots, year, "")
            ):
                response = CONFLICT
                evidence = [*evidence[:4], *_checked_evidence(active_evidence, sources)[:4]]
            else:
                response = "Atuação profissional identificada"
                evidence = _checked_evidence(active_evidence, sources)
        if (
            key == "atua_area_formacao"
            and response == UNKNOWN
            and _technology_relation(str(student.get("course") or ""), selected_evidence)
        ):
            response = "Relacionada"
            evidence = _checked_evidence(selected_evidence, sources)
        profile_evidence = [item for item in evidence if item["fonte"] != SOURCE]
        google_evidence = [item for item in evidence if item["fonte"] == SOURCE]
        google_type = {}
        if key == ORGANIZATION_QUESTION:
            evidence = profile_evidence
        if (
            key == ORGANIZATION_QUESTION
            and answers["situacao_profissional"]["resposta"] == "Atuação profissional identificada"
        ):
            company = (selected or {}).get("empresa") or next(
                (
                    item["trecho"]
                    for item in answers["situacao_profissional"]["evidencias"]
                    if item["fonte"] == "Lattes"
                    and re.search(r"/(?:instituicao_nome|instituicao)$", item["campo"])
                ),
                "",
            )
            web_data = sources.get(SOURCE)
            web_results = web_data.get("resultados") if isinstance(web_data, dict) else None
            if company and isinstance(web_results, list):
                for index, item in enumerate(web_results[:24]):
                    if not isinstance(item, dict) or item.get("pergunta") != key:
                        continue
                    citations = _checked_evidence(
                        [
                            {
                                "fonte": SOURCE,
                                "campo": f"/resultados/{index}/trecho",
                                "trecho": item.get("trecho"),
                            }
                        ],
                        sources,
                        key,
                    )
                    for label in values:
                        if citations and _supports_google_organization(
                            citations[0], company, label
                        ):
                            google_type.setdefault(label, citations[0])
            if google_type and (response != CONFLICT or len(profile_evidence) < 2):
                if response in values and _supported(
                    key, response, profile_evidence, organization_roots, year, ""
                ):
                    google_type.setdefault(response, profile_evidence[0])
                response = next(iter(google_type)) if len(google_type) == 1 else CONFLICT
                evidence = list(google_type.values())
        elif key != ORGANIZATION_QUESTION:
            evidence = (
                profile_evidence
                if response == CONFLICT
                else [*profile_evidence, *google_evidence][:8]
            )
        reason = "As fontes coletadas não permitem responder a esta pergunta."
        if response == CONFLICT and len(evidence) >= 2:
            reason = "Há informações divergentes nas evidências; a situação não foi consolidada."
        elif (
            response in values
            and evidence
            and (
                response in google_type
                or _supported(
                    key,
                    response,
                    profile_evidence,
                    organization_roots
                    if key in {"tipo_organizacao", "atua_area_formacao"}
                    else active_roots,
                    year,
                    str(student.get("course") or ""),
                )
            )
        ):
            reason = "Resposta baseada nos campos públicos citados; não equivale a confirmação pelo egresso."
        else:
            response, evidence = UNKNOWN, []
        answers[key] = {
            "pergunta": question,
            "resposta": response,
            "observacao": reason,
            "evidencias": [
                {
                    **item,
                    "url": item.get("url") or _source_url(item["fonte"], student),
                    "rotulo": item.get("rotulo") or evidence_label(item["campo"]),
                }
                for item in evidence
            ],
        }

    situation = answers["situacao_profissional"]["resposta"]
    if situation != "Atuação profissional identificada":
        for key in (
            "modalidade_atuacao",
            "tipo_organizacao",
            "atua_area_formacao",
            "contribuicao_contratacao",
        ):
            answers[key].update(
                resposta=UNKNOWN,
                evidencias=[],
                observacao="Não há atuação atual suficientemente documentada para responder.",
            )
    if answers["mudanca_apos_formacao"]["resposta"] != "Mudança documentada":
        answers["relacao_mudanca_formacao"].update(
            resposta=UNKNOWN,
            evidencias=[],
            observacao="A mudança após a conclusão não está suficientemente documentada.",
        )
    if answers["pos_graduacao"]["resposta"] in QUESTIONS["pos_graduacao"][1] and (
        answers["continuidade_academica"]["resposta"] == UNKNOWN
        or (
            answers["continuidade_academica"]["resposta"] == "Estudos posteriores identificados"
            and answers["continuidade_academica"]["evidencias"]
            == answers["pos_graduacao"]["evidencias"]
        )
    ):
        answers["continuidade_academica"].update(
            resposta="Estudos posteriores identificados",
            evidencias=answers["pos_graduacao"]["evidencias"],
            observacao="A pós-graduação documentada comprova estudos acadêmicos posteriores à formação de referência.",
        )

    output = {**content, "respostas_acompanhamento": answers, "acompanhamento_versao": 1}
    output["redes_analisadas"] = [
        source for source in content.get("redes_analisadas") or [] if source != SOURCE
    ]
    if any(item["fonte"] == SOURCE for answer in answers.values() for item in answer["evidencias"]):
        output["redes_analisadas"].append(SOURCE)
    output["situacao_profissional_atual"] = (
        situation
        if situation in {"Atuação profissional identificada", "Desemprego informado"}
        else "Situação não identificada"
    )
    output["tipo_organizacao_atual"] = (
        answers["tipo_organizacao"]["resposta"]
        if answers["tipo_organizacao"]["resposta"] in QUESTIONS["tipo_organizacao"][1]
        else "Não identificada"
    )
    relation = answers["atua_area_formacao"]["resposta"]
    output["atuacao_atual_relacao_formacao"] = (
        relation if relation in QUESTIONS["atua_area_formacao"][1] else "Não identificada"
    )
    study_answers = [
        answers[key]
        for key in ("pos_graduacao", "continuidade_academica")
        if answers[key]["resposta"] in QUESTIONS[key][1]
    ]
    output["situacao_continuidade_academica"] = (
        "Identificada" if study_answers else "Não identificada"
    )
    output["continuidade_formativa"] = (
        "Há estudos posteriores à graduação documentados nas evidências das respostas de acompanhamento."
        if study_answers
        else "As fontes coletadas não documentam estudos acadêmicos posteriores à graduação com período e situação suficientes."
    )
    academic_evidence = (
        [item for group in academic_groups for item in group] if study_answers else []
    )
    for answer in study_answers:
        academic_evidence.extend(answer["evidencias"])
    output["formacoes_detectadas"] = _source_education(academic_evidence)
    history, first_year, first_job = _source_history(sources)
    output["historico_profissional"] = history
    related_history = [
        item
        for item in history
        if _technology_relation(
            str(student.get("course") or ""),
            [
                {"campo": "/title", "trecho": item["cargo"]},
                {"campo": "/description", "trecho": item["descricao"]},
            ],
        )
    ]
    output["certificacoes"] = merge_certification_titles(
        content.get("certificacoes") or [], sources.get("LinkedIn")
    )
    if related_history:
        output["classificacao_relacao_formacao"] = (
            "Direta" if len(related_history) == len(history) else "Parcial"
        )
    schedule = next(
        (item["trecho"] for item in selected_evidence if item["campo"].endswith("/employmentType")),
        "",
    )
    output["regime_trabalho"] = {
        "full-time": "Tempo integral",
        "part-time": "Tempo parcial",
    }.get(fold_text(schedule), "")
    output["primeiro_emprego"] = first_job
    output["ano_primeiro_emprego"] = first_year
    output["ano_primeiro_emprego_calculado"] = first_year
    output["momento_insercao_profissional"] = (
        "Não identificado"
        if not first_year or not year
        else "Antes ou durante a graduação"
        if first_year < year
        else "No ano de formação"
        if first_year == year
        else "Até 1 ano após a formação"
        if first_year == year + 1
        else "Mais de 1 ano após a formação"
    )
    output["evidencias_relacao_formacao"] = list(
        dict.fromkeys(
            [
                f"{item['fonte']}: {item['trecho']}"
                for item in answers["atua_area_formacao"]["evidencias"]
                if re.search(
                    r"/(title|positionTitle|description|descricao|atividades)$", item["campo"]
                )
            ]
        )
    )[:6]
    output["evidencias"] = []
    for answer in answers.values():
        for item in answer["evidencias"]:
            entry = {"fonte": item["fonte"], "campo": item["campo"], "descricao": item["trecho"]}
            if entry not in output["evidencias"]:
                output["evidencias"].append(entry)
    supporting = list(reference_citations)
    for path, record in _professional_records(sources.get("LinkedIn")):
        if record.get("description"):
            supporting.append(
                {
                    "fonte": "LinkedIn",
                    "campo": f"{path}/description",
                    "trecho": record["description"],
                }
            )
    for item in _checked_evidence(supporting, sources):
        entry = {"fonte": item["fonte"], "campo": item["campo"], "descricao": item["trecho"]}
        if not any(
            existing["fonte"] == entry["fonte"] and existing["descricao"] == entry["descricao"]
            for existing in output["evidencias"]
        ):
            output["evidencias"].append(entry)
    output["evidencias"] = output["evidencias"][:16]
    if situation != "Atuação profissional identificada":
        output.update(cargo_atual="", empresa_atual="")
    else:
        if selected:
            output.update(cargo_atual=selected["cargo"], empresa_atual=selected["empresa"])
        else:
            current_items = _current_lattes_items(answers["situacao_profissional"]["evidencias"])
            output["cargo_atual"] = next(
                (
                    item["trecho"]
                    for item in current_items
                    if re.search(r"/(cargo_funcao|enquadramento|vinculo)$", item["campo"])
                ),
                "",
            )
            output["empresa_atual"] = next(
                (
                    item["trecho"]
                    for item in current_items
                    if re.search(r"/(instituicao_nome|instituicao)$", item["campo"])
                ),
                "",
            )
    suggestion = organization_suggestion(output)
    if suggestion is None:
        output.pop("sugestao_organizacao", None)
    else:
        output["sugestao_organizacao"] = suggestion
    # Limitações escritas pelo modelo podem contradizer a própria coleta. Mantém
    # avisos operacionais e explicita as lacunas verificáveis do relatório final.
    limitations = [reference_note] if reference_note else []
    limitations.extend(
        text
        for text in content.get("limitacoes") or []
        if re.search(r"google|agente omitiu|não foi possível consultar|indisponível", text, re.I)
    )
    if not history:
        limitations.append(
            "As fontes preservadas não forneceram histórico profissional estruturado."
        )
    elif any("não informado" in item["periodo"].lower() for item in history):
        limitations.append(
            "Há experiências com períodos incompletos; a ordenação e a duração podem ser limitadas."
        )
    if output["empresa_atual"] and output["tipo_organizacao_atual"] == "Não identificada":
        limitations.append(
            "A natureza jurídica da organização atual não foi confirmada por fonte verificável."
        )
    limitations.append(
        "Os perfis são declarações públicas e podem estar desatualizados; a data da coleta não comprova atualização dos vínculos."
    )
    output["limitacoes"] = list(dict.fromkeys(limitations))
    output.update(build_report_narratives(output, student, roles, related_history, reference_note))
    return output


def organization_suggestion(content: dict[str, Any]) -> dict[str, str] | None:
    suggestion = content.get("sugestao_organizacao")
    company = content.get("empresa_atual")
    organization = (content.get("respostas_acompanhamento") or {}).get(ORGANIZATION_QUESTION) or {}
    if (
        isinstance(suggestion, dict)
        and isinstance(company, str)
        and 0 < len(company) <= 250
        and isinstance(suggestion.get("empresa"), str)
        and fold_text(suggestion["empresa"]) == fold_text(company)
        and suggestion.get("tipo") in QUESTIONS[ORGANIZATION_QUESTION][1]
        and organization.get("resposta") == UNKNOWN
        and content.get("tipo_organizacao_atual") == "Não identificada"
    ):
        return {"empresa": company, "tipo": suggestion["tipo"]}
    return None


def followup_summary(content: dict[str, Any]) -> str:
    """Síntese determinada pelos resultados; não reaproveita causalidade gerada pelo modelo."""
    status = content.get("situacao_profissional_atual")
    if status == "Atuação profissional identificada":
        text = "As fontes consultadas registram atuação profissional atual."
    elif status == "Desemprego informado":
        text = "As fontes consultadas registram declaração de desemprego."
    else:
        text = "As fontes consultadas não permitem confirmar a situação profissional atual."
    relation = content.get("atuacao_atual_relacao_formacao")
    if status == "Atuação profissional identificada" and relation in {
        "Relacionada",
        "Parcialmente relacionada",
        "Não relacionada",
    }:
        text += f" A atuação foi classificada como {relation.lower()} à graduação informada."
    continuity = content.get("situacao_continuidade_academica")
    text += (
        " Há registro de continuidade acadêmica após a graduação."
        if continuity == "Identificada"
        else " A continuidade acadêmica após a graduação não foi identificada."
    )
    text += " A ausência de informação não comprova desemprego nem ausência de estudos."
    return text
