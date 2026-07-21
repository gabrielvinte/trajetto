import requests
from config import settings
from backend.utils.normalization import extract_username


def get_linkedin_data(url: str) -> dict:
    if not url:
        return {}

    username = extract_username(url, "linkedin")
    if not username:
        return {"erro": "URL/username do LinkedIn inválido"}

    if not settings.linkdapi_key:
        return {
            "integration_status": "missing_key",
            "rede": "LinkedIn",
            "username": username,
            "mensagem": "LINKDAPI_KEY não configurada. A coleta real do LinkedIn não foi executada.",
        }

    endpoint = f"https://linkdapi.com/api/v1/profile/full?username={username}"
    headers = {"X-linkdapi-apikey": settings.linkdapi_key}

    try:
        response = requests.get(endpoint, headers=headers, timeout=25)
        if response.status_code == 200:
            return response.json()
        return {"erro": f"LinkdAPI retornou status {response.status_code}", "username": username}
    except requests.RequestException as exc:
        return {"erro": f"Falha ao consultar LinkdAPI: {exc}", "username": username}
    except ValueError as exc:
        return {"erro": f"Resposta inválida da LinkdAPI: {exc}", "username": username}
