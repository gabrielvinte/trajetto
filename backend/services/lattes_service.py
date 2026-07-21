from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import unicodedata
import uuid
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

import requests
from bs4 import BeautifulSoup


LATTES_ID_PATTERN = re.compile(r"(?<!\d)(\d{16})(?!\d)")
DEFAULT_SEARCH_URL = "https://html.duckduckgo.com/html/"


class LattesIntegrationError(RuntimeError):
    """Erro controlado da integração com o ScriptLattes."""


def normalize_text(value: Any) -> str:
    text = str(value or "").strip().lower()
    text = unicodedata.normalize("NFD", text)
    text = "".join(
        character
        for character in text
        if unicodedata.category(character) != "Mn"
    )
    return re.sub(r"\s+", " ", text)


def extract_lattes_id(value: str | None) -> str:
    if not value:
        return ""

    match = LATTES_ID_PATTERN.search(str(value))
    return match.group(1) if match else ""


def canonical_lattes_url(lattes_id: str) -> str:
    return f"http://lattes.cnpq.br/{lattes_id}"


def _decode_duckduckgo_url(href: str) -> str:
    if not href:
        return ""

    if href.startswith("//"):
        href = f"https:{href}"

    parsed = urlparse(href)
    query = parse_qs(parsed.query)

    if "uddg" in query and query["uddg"]:
        return unquote(query["uddg"][0])

    return href


def _candidate_score(
    expected_name: str,
    title: str,
    snippet: str,
    institution: str = "",
    course: str = "",
) -> int:
    expected = normalize_text(expected_name)
    title_normalized = normalize_text(title)
    snippet_normalized = normalize_text(snippet)
    context = f"{title_normalized} {snippet_normalized}".strip()

    score = round(
        SequenceMatcher(None, expected, title_normalized).ratio() * 45
    )

    if expected and expected in context:
        score += 35

    normalized_institution = normalize_text(institution)
    if normalized_institution and normalized_institution in context:
        score += 12

    normalized_course = normalize_text(course)
    if normalized_course and normalized_course in context:
        score += 8

    return min(score, 100)


def search_lattes_candidates(
    name: str,
    institution: str = "",
    course: str = "",
    limit: int = 5,
) -> list[dict[str, Any]]:
    """
    Descobre currículos públicos pelo nome usando resultados de busca.

    Esta função não executa o ScriptLattes. Ela apenas encontra URLs/IDs
    candidatos que poderão ser entregues ao extrator.
    """
    clean_name = str(name or "").strip()
    if not clean_name:
        return []

    query_parts = [f'"{clean_name}"', "site:lattes.cnpq.br"]

    if institution:
        query_parts.append(f'"{institution}"')

    response = requests.get(
        DEFAULT_SEARCH_URL,
        params={"q": " ".join(query_parts)},
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 Chrome/126 Safari/537.36"
            )
        },
        timeout=25,
    )
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")
    candidates: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for result in soup.select(".result"):
        anchor = result.select_one(".result__a")

        if anchor is None:
            continue

        title = anchor.get_text(" ", strip=True)
        href = _decode_duckduckgo_url(anchor.get("href", ""))

        snippet_element = result.select_one(".result__snippet")
        snippet = (
            snippet_element.get_text(" ", strip=True)
            if snippet_element is not None
            else ""
        )

        lattes_id = extract_lattes_id(href)

        if not lattes_id:
            lattes_id = extract_lattes_id(
                f"{title} {snippet} {result.get_text(' ', strip=True)}"
            )

        if not lattes_id or lattes_id in seen_ids:
            continue

        seen_ids.add(lattes_id)

        candidates.append(
            {
                "id_lattes": lattes_id,
                "url": canonical_lattes_url(lattes_id),
                "titulo": title,
                "resumo": snippet,
                "score": _candidate_score(
                    expected_name=clean_name,
                    title=title,
                    snippet=snippet,
                    institution=institution,
                    course=course,
                ),
            }
        )

    candidates.sort(
        key=lambda candidate: candidate["score"],
        reverse=True,
    )

    return candidates[:limit]


def _replace_config_value(
    content: str,
    key: str,
    value: str,
) -> str:
    line = f"{key} = {value}"
    pattern = re.compile(
        rf"(?m)^\s*{re.escape(key)}\s*=.*$"
    )

    if pattern.search(content):
        return pattern.sub(line, content, count=1)

    return f"{content.rstrip()}\n{line}\n"


def _safe_group_name(name: str) -> str:
    text = normalize_text(name)
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return text or "trajetto-lattes"


def _load_generated_json(
    output_dir: Path,
    lattes_id: str,
) -> tuple[dict[str, Any], Path]:
    json_files = [
        path
        for path in output_dir.rglob("*.json")
        if path.name.lower() not in {"rede.json", "network.json"}
    ]

    if not json_files:
        raise LattesIntegrationError(
            "O ScriptLattes terminou sem gerar o JSON individual."
        )

    fallback: tuple[dict[str, Any], Path] | None = None

    for json_path in json_files:
        try:
            with json_path.open("r", encoding="utf-8") as file:
                data = json.load(file)
        except (OSError, json.JSONDecodeError):
            continue

        if fallback is None:
            fallback = (data, json_path)

        serialized_head = json.dumps(
            data.get("informacoes_pessoais", data),
            ensure_ascii=False,
        )[:3000]

        if lattes_id in serialized_head or lattes_id in json_path.name:
            return data, json_path

    if fallback is not None:
        return fallback

    raise LattesIntegrationError(
        "Os arquivos JSON gerados não puderam ser lidos."
    )


def run_script_lattes(
    lattes_id: str,
    student_name: str,
) -> dict[str, Any]:
    """
    Executa o ScriptLattes em um subprocesso isolado para um pesquisador.
    """
    script_dir_value = os.environ.get("SCRIPTLATTES_DIR", "").strip()

    if not script_dir_value:
        raise LattesIntegrationError(
            "Defina SCRIPTLATTES_DIR no arquivo .env."
        )

    script_dir = Path(script_dir_value).expanduser().resolve()
    script_entry = script_dir / "scriptLattes.py"

    if not script_entry.is_file():
        raise LattesIntegrationError(
            f"scriptLattes.py não encontrado em: {script_dir}"
        )

    template_value = os.environ.get(
        "SCRIPTLATTES_TEMPLATE",
        str(script_dir / "exemplo" / "teste-01.config"),
    )
    template_path = Path(template_value).expanduser().resolve()

    if not template_path.is_file():
        raise LattesIntegrationError(
            f"Template de configuração não encontrado: {template_path}"
        )

    runs_root = Path(
        os.environ.get(
            "LATTES_RUNS_DIR",
            str(Path.cwd() / "data" / "lattes_runs"),
        )
    ).expanduser().resolve()
    runs_root.mkdir(parents=True, exist_ok=True)

    run_id = (
        datetime.now().strftime("%Y%m%d_%H%M%S")
        + "_"
        + uuid.uuid4().hex[:8]
    )
    run_dir = runs_root / run_id
    output_dir = run_dir / "saida"
    run_dir.mkdir(parents=True, exist_ok=False)
    output_dir.mkdir(parents=True, exist_ok=True)

    list_path = run_dir / "pesquisador.list"
    config_path = run_dir / "trajetto.config"

    list_path.write_text(
        f"{lattes_id}, {student_name}\n",
        encoding="utf-8",
    )

    config_content = template_path.read_text(encoding="utf-8")
    config_content = _replace_config_value(
        config_content,
        "global-nome_do_grupo",
        _safe_group_name(student_name),
    )
    config_content = _replace_config_value(
        config_content,
        "global-arquivo_de_entrada",
        list_path.as_posix(),
    )
    config_content = _replace_config_value(
        config_content,
        "global-diretorio_de_saida",
        f"{output_dir.as_posix()}/",
    )
    config_content = _replace_config_value(
        config_content,
        "global-itens_ate_o_ano",
        str(datetime.now().year),
    )

    # Para um único egresso, os grafos não são necessários.
    config_content = _replace_config_value(
        config_content,
        "grafo-mostrar_grafo_de_colaboracoes",
        "nao",
    )

    config_path.write_text(
        config_content,
        encoding="utf-8",
    )

    timeout_seconds = int(
        os.environ.get("LATTES_TIMEOUT_SECONDS", "300")
    )

    environment = os.environ.copy()
    environment["PYTHONUTF8"] = "1"

    command = [
        sys.executable,
        str(script_entry),
        str(config_path),
    ]

    try:
        process = subprocess.run(
            command,
            cwd=str(script_dir),
            env=environment,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_seconds,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise LattesIntegrationError(
            f"O ScriptLattes excedeu {timeout_seconds} segundos."
        ) from exc

    if process.returncode != 0:
        log = (
            f"{process.stdout}\n{process.stderr}"
        ).strip()[-5000:]

        raise LattesIntegrationError(
            "O ScriptLattes terminou com erro. "
            f"Log final:\n{log}"
        )

    raw_data, json_path = _load_generated_json(
        output_dir=output_dir,
        lattes_id=lattes_id,
    )

    return {
        "raw_data": raw_data,
        "json_path": str(json_path),
        "run_directory": str(run_dir),
        "stdout": process.stdout[-3000:],
    }


def _limit_value(
    value: Any,
    max_items: int = 8,
    depth: int = 0,
) -> Any:
    """
    Reduz o JSON antes de enviá-lo ao modelo, evitando prompts gigantes.
    O JSON completo continua salvo no diretório da execução.
    """
    if depth >= 6:
        return str(value)[:1000]

    if isinstance(value, list):
        return [
            _limit_value(item, max_items=max_items, depth=depth + 1)
            for item in value[:max_items]
        ]

    if isinstance(value, dict):
        return {
            str(key): _limit_value(
                item,
                max_items=max_items,
                depth=depth + 1,
            )
            for key, item in value.items()
        }

    if isinstance(value, str):
        return value[:2500]

    return value


def compact_lattes_data(
    raw_data: dict[str, Any],
) -> dict[str, Any]:
    selected_keys = [
        "informacoes_pessoais",
        "formacao_academica",
        "atuacao_profissional",
        "projetos_pesquisa",
        "projetos_extensao",
        "projetos_desenvolvimento",
        "areas_de_atuacao",
        "producao_bibliografica",
        "producao_tecnica",
        "patentes_registros",
        "orientacoes",
        "eventos",
        "premios_titulos",
        "idiomas",
        "estatisticas",
    ]

    selected = {
        key: raw_data.get(key)
        for key in selected_keys
        if raw_data.get(key) not in (None, "", [], {})
    }

    # Caso a versão do ScriptLattes produza outra estrutura,
    # mantém uma amostra controlada do JSON.
    if not selected:
        selected = raw_data

    max_items = int(
        os.environ.get("LATTES_MAX_ITEMS_PER_SECTION", "8")
    )

    return _limit_value(
        selected,
        max_items=max_items,
    )


def get_lattes_data(
    student_name: str,
    lattes_url_or_id: str = "",
    institution: str = "",
    course: str = "",
) -> dict[str, Any]:
    """
    Descobre o currículo pelo nome e executa o ScriptLattes.

    Retorna erro estruturado em vez de interromper as demais fontes.
    """
    candidates: list[dict[str, Any]] = []

    try:
        lattes_id = extract_lattes_id(lattes_url_or_id)

        if not lattes_id:
            candidates = search_lattes_candidates(
                name=student_name,
                institution=institution,
                course=course,
            )

            if not candidates:
                return {
                    "encontrado": False,
                    "status": "nao_encontrado",
                    "erro": (
                        "Nenhum currículo Lattes foi encontrado "
                        "automaticamente pelo nome."
                    ),
                }

            best_candidate = candidates[0]
            minimum_score = int(
                os.environ.get("LATTES_AUTO_SCORE", "65")
            )

            if best_candidate["score"] < minimum_score:
                return {
                    "encontrado": False,
                    "status": "confirmacao_necessaria",
                    "erro": (
                        "Foram encontrados candidatos, mas nenhum "
                        "atingiu a confiança mínima."
                    ),
                    "candidatos": candidates,
                }

            lattes_id = best_candidate["id_lattes"]
        else:
            best_candidate = {
                "id_lattes": lattes_id,
                "url": canonical_lattes_url(lattes_id),
                "score": 100,
                "titulo": student_name,
                "resumo": "ID informado diretamente.",
            }

        execution = run_script_lattes(
            lattes_id=lattes_id,
            student_name=student_name,
        )

        return {
            "encontrado": True,
            "status": "extraido",
            "fonte": "Lattes",
            "id_lattes": lattes_id,
            "url": canonical_lattes_url(lattes_id),
            "score_descoberta": best_candidate.get("score"),
            "candidato": best_candidate,
            "dados": compact_lattes_data(
                execution["raw_data"]
            ),
            "arquivo_json": execution["json_path"],
        }

    except requests.RequestException as exc:
        return {
            "encontrado": False,
            "status": "erro_busca",
            "erro": f"Falha ao pesquisar o Lattes: {exc}",
            "candidatos": candidates,
        }
    except (OSError, ValueError, LattesIntegrationError) as exc:
        return {
            "encontrado": False,
            "status": "erro_extracao",
            "erro": str(exc),
            "candidatos": candidates,
        }
