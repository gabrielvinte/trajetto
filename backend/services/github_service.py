import requests
from config import settings
from backend.utils.normalization import extract_username


def get_github_data(url: str) -> dict:
    if not url:
        return {}

    username = extract_username(url, "github")
    if not username:
        return {"erro": "URL/username do GitHub inválido"}

    headers = {"Accept": "application/vnd.github.v3+json"}
    if settings.github_token:
        headers["Authorization"] = f"Bearer {settings.github_token}"

    try:
        user_response = requests.get(f"https://api.github.com/users/{username}", headers=headers, timeout=25)
        repos_response = requests.get(
            f"https://api.github.com/users/{username}/repos?sort=updated&per_page=8&type=owner",
            headers=headers,
            timeout=25,
        )

        if user_response.status_code != 200:
            return {"erro": f"GitHub retornou status {user_response.status_code} ao buscar usuário", "username": username}

        user_data = user_response.json()
        repos_data = repos_response.json() if repos_response.status_code == 200 else []

        projects = []
        if isinstance(repos_data, list):
            for repo in repos_data:
                projects.append({
                    "nome": repo.get("name"),
                    "descricao": repo.get("description"),
                    "linguagem": repo.get("language"),
                    "topicos": repo.get("topics", []),
                    "url": repo.get("html_url"),
                    "atualizado_em": repo.get("updated_at"),
                    "estrelas": repo.get("stargazers_count"),
                })

        return {
            "username": username,
            "nome": user_data.get("name"),
            "bio": user_data.get("bio"),
            "empresa": user_data.get("company"),
            "localizacao": user_data.get("location"),
            "blog": user_data.get("blog"),
            "perfil": user_data.get("html_url"),
            "repositorios_publicos": user_data.get("public_repos"),
            "projetos_recentes": projects,
        }
    except requests.RequestException as exc:
        return {"erro": f"Falha ao consultar GitHub: {exc}", "username": username}
    except ValueError as exc:
        return {"erro": f"Resposta inválida do GitHub: {exc}", "username": username}
