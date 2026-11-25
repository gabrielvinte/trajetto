from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Any

from config import BASE_DIR

LATTES_ID_PATTERN = re.compile(r"(?<!\d)(\d{16})(?!\d)")
MAX_LATTES_JSON_BYTES = 16 * 1024 * 1024


class LattesIntegrationError(RuntimeError):
    """Erro controlado da integração local com o ScriptLattes."""


def normalize_text(value: Any) -> str:
    text = str(value or "").strip().lower()
    text = unicodedata.normalize("NFD", text)
    text = "".join(character for character in text if unicodedata.category(character) != "Mn")
    return re.sub(r"\s+", " ", text)


def extract_lattes_id(value: str | None) -> str:
    match = LATTES_ID_PATTERN.search(str(value or ""))
    return match.group(1) if match else ""


def canonical_lattes_url(lattes_id: str) -> str:
    return f"https://lattes.cnpq.br/{lattes_id}"


def _subprocess_environment() -> dict[str, str]:
    # O coletor precisa do ambiente do sistema, nunca das credenciais do Trajetto.
    allowed = {
        "SYSTEMROOT",
        "WINDIR",
        "COMSPEC",
        "PATH",
        "PATHEXT",
        "TEMP",
        "TMP",
        "TMPDIR",
        "HOME",
        "USERPROFILE",
        "HOMEDRIVE",
        "HOMEPATH",
        "APPDATA",
        "LOCALAPPDATA",
        "PROGRAMFILES",
        "PROGRAMFILES(X86)",
        "PROGRAMDATA",
        "LANG",
        "LC_ALL",
        "DISPLAY",
        "XDG_CACHE_HOME",
        "XDG_RUNTIME_DIR",
        "SSL_CERT_FILE",
        "SSL_CERT_DIR",
        "REQUESTS_CA_BUNDLE",
    }
    environment = {key: value for key, value in os.environ.items() if key.upper() in allowed}
    environment["PYTHONUTF8"] = "1"
    return environment


def _replace_config_value(
    content: str,
    key: str,
    value: str,
) -> str:
    line = f"{key} = {value}"
    pattern = re.compile(rf"(?m)^\s*{re.escape(key)}\s*=.*$")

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
        raise LattesIntegrationError("O ScriptLattes terminou sem gerar o JSON individual.")

    for json_path in json_files:
        try:
            if (
                json_path.is_symlink()
                or not json_path.resolve().is_relative_to(output_dir.resolve())
                or json_path.stat().st_size > MAX_LATTES_JSON_BYTES
            ):
                continue
            with json_path.open("r", encoding="utf-8") as file:
                data = json.load(file)
        except (OSError, UnicodeError, ValueError, RecursionError):
            continue
        if not isinstance(data, dict):
            continue
        personal = data.get("informacoes_pessoais")
        # O nome do arquivo ou uma citação ao ID não comprovam a identidade do currículo.
        if isinstance(personal, dict) and str(personal.get("id_lattes")) == lattes_id:
            return data, json_path
    raise LattesIntegrationError("O currículo gerado não corresponde ao identificador solicitado.")


def run_script_lattes(
    lattes_id: str,
    student_name: str,
) -> dict[str, Any]:
    """Executa o ScriptLattes em diretório temporário e descarta os artefatos ao final."""
    if not isinstance(lattes_id, str) or not re.fullmatch(r"[0-9]{16}", lattes_id):
        raise LattesIntegrationError("Informe um identificador Lattes válido.")
    if (
        not isinstance(student_name, str)
        or not 1 <= len(student_name.strip()) <= 120
        or any(ord(character) < 32 or ord(character) == 127 for character in student_name)
    ):
        raise LattesIntegrationError("Informe um nome válido para a consulta Lattes.")
    default_script_dir = BASE_DIR / "integrations" / "scriptLattes"
    script_dir = (
        Path(os.environ.get("SCRIPTLATTES_DIR", str(default_script_dir)).strip())
        .expanduser()
        .resolve()
    )
    script_entry = script_dir / "scriptLattes.py"

    if not script_entry.is_file():
        raise LattesIntegrationError("O componente de consulta Lattes não está disponível.")

    template_path = (
        Path(
            os.environ.get("SCRIPTLATTES_TEMPLATE", str(script_dir / "exemplo" / "teste-01.config"))
        )
        .expanduser()
        .resolve()
    )
    if not template_path.is_file():
        raise LattesIntegrationError("A configuração da consulta Lattes não está disponível.")

    timeout_seconds = int(os.environ.get("LATTES_TIMEOUT_SECONDS", "120"))
    environment = _subprocess_environment()

    with tempfile.TemporaryDirectory(prefix="trajetto_lattes_") as temp_dir:
        run_dir = Path(temp_dir)
        output_dir = run_dir / "saida"
        output_dir.mkdir(parents=True, exist_ok=True)

        list_path = run_dir / "pesquisador.list"
        config_path = run_dir / "trajetto.config"
        # A lista usa vírgula como separador e # como comentário; o nome é somente texto.
        list_name = re.sub(r"[,#;]", " ", student_name).strip()
        list_path.write_text(f"{lattes_id}, {list_name}\n", encoding="utf-8")

        config_content = template_path.read_text(encoding="utf-8")
        config_content = _replace_config_value(
            config_content, "global-nome_do_grupo", _safe_group_name(student_name)
        )
        config_content = _replace_config_value(
            config_content, "global-arquivo_de_entrada", list_path.as_posix()
        )
        config_content = _replace_config_value(
            config_content, "global-diretorio_de_saida", f"{output_dir.as_posix()}/"
        )
        config_content = _replace_config_value(
            config_content,
            "global-diretorio_de_armazenamento_de_cvs",
            f"{run_dir.as_posix()}/cache/",
        )
        config_content = _replace_config_value(
            config_content, "global-itens_ate_o_ano", str(datetime.now().year)
        )
        config_content = _replace_config_value(
            config_content, "grafo-mostrar_grafo_de_colaboracoes", "nao"
        )
        config_path.write_text(config_content, encoding="utf-8")

        try:
            process = subprocess.run(
                [sys.executable, str(script_entry), str(config_path)],
                cwd=str(script_dir),
                env=environment,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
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
            raise LattesIntegrationError("A consulta Lattes não pôde ser concluída.")

        raw_data, _ = _load_generated_json(output_dir=output_dir, lattes_id=lattes_id)
        return {
            "raw_data": raw_data,
        }


def _limit_value(
    value: Any,
    max_items: int = 8,
    depth: int = 0,
) -> Any:
    """Reduz o JSON antes de enviá-lo ao modelo, evitando prompts desnecessariamente grandes."""
    if depth >= 6:
        return str(value)[:1000]

    if isinstance(value, list):
        return [
            _limit_value(item, max_items=max_items, depth=depth + 1) for item in value[:max_items]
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
        "linhas_de_pesquisa",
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

    max_items = int(os.environ.get("LATTES_MAX_ITEMS_PER_SECTION", "8"))

    compact = {}
    for key, value in selected.items():
        if key in {"formacao_academica", "atuacao_profissional"} and isinstance(value, list):
            compact[key] = [
                _limit_value(item, max_items=max_items, depth=2)
                for item in value[: max(max_items, 50)]
            ]
        else:
            compact[key] = _limit_value(value, max_items=max_items, depth=1)
    return compact


def get_lattes_data(
    student_name: str,
    lattes_url_or_id: str = "",
    institution: str = "",
    course: str = "",
) -> dict[str, Any]:
    """Extrai exatamente o currículo Lattes informado no formulário."""
    del institution, course

    lattes_id = extract_lattes_id(lattes_url_or_id)
    if not lattes_id:
        return {
            "encontrado": False,
            "status": "link_invalido",
            "erro": "Informe um link ou ID Lattes válido com 16 dígitos.",
        }

    try:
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
            "dados": execution["raw_data"],
        }
    except (OSError, ValueError, LattesIntegrationError):
        return {
            "encontrado": False,
            "status": "erro_extracao",
            "fonte": "Lattes",
            "id_lattes": lattes_id,
            "url": canonical_lattes_url(lattes_id),
            "erro": "Não foi possível coletar o currículo Lattes nesta consulta.",
        }
