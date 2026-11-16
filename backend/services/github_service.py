from __future__ import annotations

import re
from typing import Any

import requests

from backend.services.http_transport import read_response_json
from backend.utils.normalization import extract_username
from config import settings


def _headers() -> dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "Trajetto/1.0",
    }
    if settings.github_token:
        headers["Authorization"] = f"Bearer {settings.github_token}"
    return headers


def get_github_data(url_or_username: str) -> dict[str, Any]:
    """Coleta um perfil GitHub explicitamente informado como fonte complementar."""
    username = extract_username(url_or_username, "github")
    if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})", username):
        return {"erro": "Link ou username do GitHub inválido."}

    try:
        user_response = requests.get(
            f"https://api.github.com/users/{username}",
            headers=_headers(),
            timeout=25,
            allow_redirects=False,
            stream=True,
        )
        if user_response.status_code != 200:
            user_response.close()
            return {
                "erro": f"GitHub retornou status {user_response.status_code} ao buscar o usuário.",
                "username": username,
            }

        user_data = read_response_json(user_response)
        if not isinstance(user_data, dict):
            raise ValueError("Estrutura inesperada do perfil.")
        repos_response = requests.get(
            f"https://api.github.com/users/{username}/repos",
            params={"sort": "updated", "per_page": 8, "type": "owner"},
            headers=_headers(),
            timeout=25,
            allow_redirects=False,
            stream=True,
        )

        if repos_response.status_code == 200:
            repos_data = read_response_json(repos_response)
        else:
            repos_response.close()
            repos_data = []
        projects = []
        if isinstance(repos_data, list):
            for repo in repos_data[:8]:
                if not isinstance(repo, dict):
                    continue
                projects.append(
                    {
                        "nome": repo.get("name"),
                        "descricao": repo.get("description"),
                        "linguagem": repo.get("language"),
                        "url": repo.get("html_url"),
                        "atualizado_em": repo.get("updated_at"),
                    }
                )

        return {
            "username": username,
            "nome": user_data.get("name"),
            "bio": user_data.get("bio"),
            "empresa": user_data.get("company"),
            "localizacao": user_data.get("location"),
            "perfil": user_data.get("html_url"),
            "projetos_recentes": projects,
        }
    except requests.RequestException:
        return {"erro": "Não foi possível consultar o GitHub.", "username": username}
    except ValueError:
        return {"erro": "O GitHub retornou uma resposta inválida.", "username": username}
