from __future__ import annotations

import html
import io
import re
from collections.abc import Iterable
from datetime import datetime, timedelta, timezone
from typing import Any

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from backend.analysis import normalize_followup
from backend.followup import (
    evidence_label,
    followup_summary,
    ground_followup,
    organization_suggestion,
)
from backend.google_research import SOURCE, public_source_url

PAGE_WIDTH, _ = A4
MARGIN_X = 18 * mm
MARGIN_Y = 18 * mm
CONTENT_WIDTH = PAGE_WIDTH - (2 * MARGIN_X)


def _txt(value: Any, fallback: str = "Não informado") -> str:
    text = str(value or "").strip()
    return text if text else fallback


def _esc(value: Any, fallback: str = "Não informado") -> str:
    return html.escape(_txt(value, fallback))


def _styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "TrajettoTitle",
            parent=base["Title"],
            fontName="Helvetica-Bold",
            fontSize=20,
            leading=24,
            textColor=colors.HexColor("#172033"),
            alignment=TA_LEFT,
            spaceAfter=8,
        ),
        "subtitle": ParagraphStyle(
            "TrajettoSubtitle",
            parent=base["BodyText"],
            fontSize=9.5,
            leading=14,
            textColor=colors.HexColor("#687083"),
            spaceAfter=14,
        ),
        "section": ParagraphStyle(
            "TrajettoSection",
            parent=base["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=12,
            leading=15,
            textColor=colors.HexColor("#172033"),
            spaceBefore=12,
            spaceAfter=7,
            keepWithNext=True,
        ),
        "body": ParagraphStyle(
            "TrajettoBody",
            parent=base["BodyText"],
            fontSize=9.3,
            leading=14,
            textColor=colors.HexColor("#31384A"),
            spaceAfter=5,
        ),
        "small": ParagraphStyle(
            "TrajettoSmall",
            parent=base["BodyText"],
            fontSize=8,
            leading=11,
            textColor=colors.HexColor("#687083"),
        ),
        "item_title": ParagraphStyle(
            "TrajettoItemTitle",
            parent=base["BodyText"],
            fontSize=9.3,
            leading=14,
            textColor=colors.HexColor("#31384A"),
            spaceAfter=5,
            keepWithNext=True,
        ),
        "label": ParagraphStyle(
            "TrajettoLabel",
            parent=base["BodyText"],
            fontName="Helvetica-Bold",
            fontSize=7.5,
            leading=10,
            textColor=colors.HexColor("#687083"),
        ),
    }


def _section(story: list, title: str, styles: dict[str, ParagraphStyle]) -> None:
    story.append(Paragraph(_esc(title), styles["section"]))


def _info_table(items: Iterable[tuple[str, Any]], styles: dict[str, ParagraphStyle]) -> Table:
    rows = []
    for label, value in items:
        rows.append(
            [
                Paragraph(_esc(label), styles["label"]),
                Paragraph(_esc(value), styles["body"]),
            ]
        )
    table = Table(rows, colWidths=[48 * mm, CONTENT_WIDTH - 48 * mm], hAlign="LEFT")
    table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#E2E6EE")),
            ]
        )
    )
    return table


def _bullets(items: Iterable[Any], styles: dict[str, ParagraphStyle], fallback: str) -> list:
    values = [str(item).strip() for item in (items or []) if str(item).strip()]
    if not values:
        return [Paragraph(_esc(fallback), styles["small"])]
    return [Paragraph(f"- {_esc(item)}", styles["body"]) for item in values]


def _filename(name: str, prefix: str) -> str:
    safe = re.sub(r"[^a-zA-Z0-9_-]+", "_", _txt(name, "egresso"))
    safe = safe.strip("_") or "egresso"
    return f"{prefix}_{safe}.pdf"


def build_egresso_pdf(payload: dict[str, Any]) -> tuple[bytes, str]:
    content = normalize_followup(payload.get("extracted_content") or {})
    if content.get("respostas_acompanhamento"):
        content = ground_followup(content, payload.get("raw_data") or {}, payload)
    elif content:
        content["conclusao_institucional"] = followup_summary(content)
    name = payload.get("student_name") or content.get("nome") or "Egresso"
    course = payload.get("course") or content.get("curso_institucional") or content.get("formacao")
    graduation_year = payload.get("graduation_year") or content.get("ano_formacao_institucional")
    suggestion = organization_suggestion(content)
    organization_type = (
        f"{suggestion['tipo']} (sugerida pelo agente, sem fonte confirmada)"
        if suggestion
        else content.get("tipo_organizacao_atual")
    )
    styles = _styles()

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=MARGIN_X,
        rightMargin=MARGIN_X,
        topMargin=MARGIN_Y,
        bottomMargin=MARGIN_Y,
        title=f"Trajetto - {name}",
    )

    story: list = [
        Paragraph("Trajetto - Relatório individual de egresso", styles["title"]),
        Paragraph(
            "Continuidade na vida acadêmica, inserção profissional e comparação com a formação recebida.",
            styles["subtitle"],
        ),
        _info_table(
            [
                ("Egresso", name),
                ("Curso no CEST", course),
                ("Ano de formação no cadastro", graduation_year),
                ("Situação profissional", content.get("situacao_profissional_atual")),
                ("Tipo de organização", organization_type),
                ("Cargo atual", content.get("cargo_atual")),
                ("Empresa atual", content.get("empresa_atual")),
                ("Área de atuação", content.get("area_atuacao")),
                ("Relação com a formação", content.get("classificacao_relacao_formacao")),
            ],
            styles,
        ),
        Spacer(1, 4 * mm),
    ]

    if content.get("consulta_fontes_em"):
        collected_at = str(content["consulta_fontes_em"])
        try:
            timestamp = datetime.fromisoformat(collected_at)
            if timestamp.tzinfo is not None:
                collected_at = timestamp.astimezone(timezone(timedelta(hours=-3))).strftime(
                    "%d/%m/%Y às %H:%M (UTC-03:00)"
                )
        except ValueError:
            pass
        story.append(
            Paragraph(
                f"Fontes consultadas em {_esc(collected_at)}.",
                styles["small"],
            )
        )
    if not content.get("acompanhamento_versao"):
        story.append(
            Paragraph(
                "Relatório gerado com critérios anteriores. Atualize a análise para revisar as informações e suas evidências.",
                styles["body"],
            )
        )
    _section(story, "Síntese da trajetória", styles)
    story.append(
        Paragraph(
            _esc(
                content.get("resumo_trajetoria"),
                "Não foi possível produzir uma síntese com os dados disponíveis.",
            ),
            styles["body"],
        )
    )

    story.append(
        KeepTogether(
            [
                Paragraph("Inserção profissional", styles["section"]),
                _info_table(
                    [
                        ("Situação atual", content.get("situacao_profissional_atual")),
                        ("Modalidade de atuação", content.get("modalidade_profissional")),
                        *(
                            ([("Dedicação informada", content["regime_trabalho"])])
                            if content.get("regime_trabalho")
                            else []
                        ),
                        (
                            "Primeiro registro e graduação",
                            content.get("momento_insercao_profissional"),
                        ),
                        ("Primeiro emprego identificado", content.get("primeiro_emprego")),
                        (
                            "Ano do primeiro emprego",
                            content.get("ano_primeiro_emprego_calculado")
                            or content.get("ano_primeiro_emprego"),
                        ),
                    ],
                    styles,
                ),
            ]
        )
    )
    story.append(Spacer(1, 2 * mm))
    story.append(
        Paragraph(
            _esc(
                content.get("insercao_profissional"),
                "Não foi possível caracterizar a inserção profissional.",
            ),
            styles["body"],
        )
    )

    _section(story, "Comparação entre a atuação do egresso e a formação recebida", styles)
    story.append(
        _info_table(
            [
                (
                    "Relação da trajetória com a formação",
                    content.get("classificacao_relacao_formacao"),
                ),
                (
                    "Atuação atual em relação ao curso",
                    content.get("atuacao_atual_relacao_formacao"),
                ),
            ],
            styles,
        )
    )
    story.append(Spacer(1, 2 * mm))
    story.append(
        Paragraph(
            _esc(
                content.get("relacao_graduacao_mercado"),
                "Os dados não permitem caracterizar a relação entre graduação e atuação profissional.",
            ),
            styles["body"],
        )
    )
    story.extend(
        _bullets(
            content.get("evidencias_relacao_formacao"),
            styles,
            "Nenhuma evidência específica foi registrada.",
        )
    )

    _section(story, "Trajetória profissional", styles)
    if content.get("desenvolvimento_profissional"):
        story.append(Paragraph(_esc(content["desenvolvimento_profissional"]), styles["body"]))
    history = content.get("historico_profissional") or []
    if not history:
        story.append(
            Paragraph("Nenhuma experiência profissional foi identificada.", styles["small"])
        )
    else:
        for item in history:
            if not isinstance(item, dict):
                continue
            title = " - ".join(
                part
                for part in [_txt(item.get("cargo"), "Experiência"), _txt(item.get("empresa"), "")]
                if part
            )
            period = _txt(item.get("periodo"), "")
            duration = _txt(item.get("duracao_aproximada"), "")
            story.append(Paragraph(f"<b>{_esc(title)}</b>", styles["item_title"]))
            if period or duration:
                story.append(
                    Paragraph(
                        _esc(" | ".join(part for part in [period, duration] if part)),
                        styles["small"],
                    )
                )
            if item.get("descricao"):
                story.append(Paragraph(_esc(item.get("descricao")), styles["body"]))
            story.append(Spacer(1, 1.5 * mm))

    _section(story, "Continuidade na vida acadêmica", styles)
    story.append(
        Paragraph(
            f"<b>Graduação de referência:</b> {_esc(course)} - Centro Universitário Santa Terezinha (CEST)",
            styles["body"],
        )
    )
    for item in content.get("formacoes_detectadas") or []:
        if not isinstance(item, dict):
            continue
        formation = " - ".join(
            part
            for part in [_txt(item.get("curso"), "Formação"), _txt(item.get("instituicao"), "")]
            if part
        )
        story.append(Paragraph(f"- {_esc(formation)}", styles["body"]))
        if item.get("periodo"):
            story.append(Paragraph(_esc(item["periodo"]), styles["small"]))
        if item.get("descricao"):
            story.append(Paragraph(_esc(item["descricao"]), styles["body"]))
    if content.get("situacao_pos_graduacao"):
        story.append(
            Paragraph(
                f"<b>Pós-graduação:</b> {_esc(content['situacao_pos_graduacao'])}", styles["body"]
            )
        )
    if isinstance(content.get("cursos_complementares"), list):
        story.append(Paragraph("<b>Cursos complementares:</b>", styles["item_title"]))
        story.extend(
            _bullets(
                content["cursos_complementares"],
                styles,
                "A coleta do LinkedIn não retornou cursos complementares.",
            )
        )
    story.append(Paragraph("<b>Certificações:</b>", styles["item_title"]))
    story.extend(
        _bullets(content.get("certificacoes"), styles, "Nenhuma certificação identificada.")
    )
    story.append(
        Paragraph(
            f"<b>Estudos após a graduação:</b> {_esc(content.get('continuidade_formativa'), 'As fontes consultadas não documentam estudos após a graduação.')}",
            styles["body"],
        )
    )

    _section(story, "Registro profissional", styles)
    story.append(
        Paragraph(
            _esc(
                content.get("registro_profissional"),
                "As fontes consultadas não documentam inscrição em conselho profissional.",
            ),
            styles["body"],
        )
    )

    _section(story, "Síntese para acompanhamento", styles)
    story.append(
        Paragraph(
            _esc(
                content.get("conclusao_institucional"),
                "Os dados disponíveis não permitem uma conclusão institucional mais específica.",
            ),
            styles["body"],
        )
    )

    _section(story, "Fontes e limitações", styles)
    story.append(
        Paragraph(
            f"<b>Fontes utilizadas:</b> {_esc(', '.join(content.get('redes_analisadas') or []) or 'Não informado')}",
            styles["body"],
        )
    )
    story.extend(
        _bullets(content.get("limitacoes"), styles, "Nenhuma limitação relevante registrada.")
    )
    citations = []
    seen = set()
    for answer in (content.get("respostas_acompanhamento") or {}).values():
        for item in answer.get("evidencias") or []:
            label = item.get("rotulo") or evidence_label(item["campo"])
            key = (item["fonte"], label, item["trecho"])
            if key not in seen:
                seen.add(key)
                citations.append(
                    (
                        item["fonte"],
                        label,
                        item["trecho"],
                        item.get("url"),
                    )
                )
    for item in content.get("evidencias") or []:
        label = evidence_label(item.get("campo") or "")
        key = (item.get("fonte"), label, item.get("descricao"))
        if key not in seen:
            seen.add(key)
            citations.append((item.get("fonte"), label, item.get("descricao"), None))
    if citations:
        _section(story, "Evidências documentadas", styles)
        by_source = {}
        for source, label, quote, url in citations:
            subject = _esc(label)
            if source == SOURCE and (url := public_source_url(url)):
                subject = (
                    f'<link href="{html.escape(url, quote=True)}" color="#1d4ed8">{subject}</link>'
                )
            by_source.setdefault(source, []).append(f"<b>{subject}:</b> {_esc(quote)}")
        for source, excerpts in by_source.items():
            story.append(
                Paragraph(f"<b>{_esc(source)}.</b> " + "; ".join(excerpts), styles["small"])
            )
            story.append(Spacer(1, 2 * mm))

    doc.build(story)
    return buffer.getvalue(), _filename(name, "trajetto")


def build_institutional_pdf(report: dict[str, Any]) -> tuple[bytes, str]:
    styles = _styles()
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=MARGIN_X,
        rightMargin=MARGIN_X,
        topMargin=MARGIN_Y,
        bottomMargin=MARGIN_Y,
        title="Trajetto - Acompanhamento de egressos",
    )

    story: list = [
        Paragraph("Trajetto - Acompanhamento de egressos", styles["title"]),
        Paragraph(
            f"Consolidação gerada em {datetime.now().strftime('%d/%m/%Y')}. Referência: IAIE do Inep, indicador 3.7.",
            styles["subtitle"],
        ),
        _info_table(
            [
                ("Egressos na seleção", report.get("total_egressos")),
                ("Situações profissionais confirmadas", report.get("known_status_count")),
                (
                    "Continuidade na vida acadêmica identificada",
                    report.get("continuidade_academica_identificada"),
                ),
                (
                    "Atuação profissional identificada",
                    report.get("atuacao_profissional_identificada"),
                ),
                (
                    "Percentual com atuação identificada",
                    f"{report.get('percentual_atuacao_profissional', 0)}%",
                ),
                ("Relação direta com a formação", report.get("relacao_direta")),
                ("Relação parcial com a formação", report.get("relacao_parcial")),
            ],
            styles,
        ),
        Spacer(1, 4 * mm),
    ]

    _section(story, "Panorama institucional", styles)
    story.append(
        Paragraph(_esc(report.get("resumo_executivo"), "Sem dados consolidados."), styles["body"])
    )

    _section(story, "Atuação atual e formação recebida", styles)
    for item in report.get("atuacao_atual_formacao") or []:
        story.append(
            Paragraph(f"- {_esc(item.get('situacao'))}: {_esc(item.get('count'))}", styles["body"])
        )

    _section(story, "Momento de inserção profissional", styles)
    for item in report.get("momentos_insercao") or []:
        story.append(
            Paragraph(f"- {_esc(item.get('momento'))}: {_esc(item.get('count'))}", styles["body"])
        )

    _section(story, "Áreas de atuação mais recorrentes", styles)
    for item in report.get("areas") or []:
        story.append(
            Paragraph(f"- {_esc(item.get('area'))}: {_esc(item.get('count'))}", styles["body"])
        )

    _section(story, "Acompanhamento por curso", styles)
    story.append(Paragraph(_esc(report.get("methodology")), styles["small"]))
    if report.get("warning"):
        story.append(Paragraph(_esc(report["warning"]), styles["small"]))
    rows = [
        [
            "Curso",
            "Total",
            "Atuação\nidentificada",
            "Desemprego\ninformado",
            "Situação não\nidentificada",
            "Continuidade\nacadêmica",
            "Atuação relacionada\nà formação",
        ]
    ]
    for row in report.get("by_course") or []:
        rows.append(
            [
                Paragraph(_esc(row.get("course")), styles["small"]),
                str(row.get("total", 0)),
                str(row.get("employed", 0)),
                str(row.get("unemployed", 0)),
                str(row.get("unknown", 0)),
                str(row.get("continuidade_academica_identificada", 0)),
                str(row.get("atuacao_relacionada_formacao", 0)),
            ]
        )
    if len(rows) == 1:
        story.append(
            Paragraph("Nenhum registro corresponde aos filtros selecionados.", styles["body"])
        )
    else:
        table = Table(
            rows,
            colWidths=[
                CONTENT_WIDTH - 130 * mm,
                12 * mm,
                20 * mm,
                22 * mm,
                24 * mm,
                24 * mm,
                28 * mm,
            ],
            repeatRows=1,
        )
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EEF1F6")),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 7),
                    ("LEADING", (0, 0), (-1, -1), 10),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#D9DEE8")),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(table)

    doc.build(story)
    return buffer.getvalue(), "trajetto_relatorio_institucional.pdf"
