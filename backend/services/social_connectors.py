from typing import Any, Callable, Dict
from backend.services.linkedin_service import get_linkedin_data
from backend.services.github_service import get_github_data

SUPPORTED_CONNECTORS: Dict[str, Callable[[str], Dict[str, Any]]] = {
    "LinkedIn": get_linkedin_data,
    "GitHub": get_github_data,
}

KNOWN_BUT_PENDING = {"Instagram", "X (Twitter)", "YouTube", "Lattes"}


def collect_social_data(networks, network_urls) -> Dict[str, Any]:
    data: Dict[str, Any] = {}
    for network in networks or []:
        url = (network_urls or {}).get(network, "")
        connector = SUPPORTED_CONNECTORS.get(network)
        if connector:
            if not url:
                data[network] = {
                    "integration_status": "missing_url",
                    "rede": network,
                    "mensagem": "Fonte selecionada, mas sem URL informada.",
                }
            else:
                data[network] = connector(url)
        elif network in KNOWN_BUT_PENDING:
            data[network] = {
                "integration_status": "pending",
                "rede": network,
                "url": url,
                "mensagem": "Conector ainda não implementado nesta versão do Trajetto.",
            }
        else:
            data[network] = {
                "integration_status": "not_supported",
                "rede": network,
                "url": url,
                "mensagem": "Rede customizada registrada, mas ainda não possui coletor automático.",
            }
    return data
