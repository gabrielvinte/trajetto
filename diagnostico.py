import argparse
import os
from pathlib import Path

from backend.errors import AnalysisServiceError
from backend.services.agent_service import analyze_with_agent, ensure_agent_configured
from config import BASE_DIR, ENV_FILE, settings


def main() -> int:
    parser = argparse.ArgumentParser(description="Confere a configuração do Trajetto.")
    parser.add_argument(
        "--testar-agente",
        action="store_true",
        help="Envia dados fictícios ao webhook e valida a análise recebida.",
    )
    args = parser.parse_args()

    print(f"Configuração: {ENV_FILE}")
    print(f"Provider: {settings.iflow_provider}")
    google_ready = bool(settings.google_client_id and settings.google_client_secret)
    print(
        "Google: "
        + (
            "credenciais preenchidas; login real ainda não verificado"
            if google_ready
            else "faltam GOOGLE_CLIENT_ID e/ou GOOGLE_CLIENT_SECRET"
        )
    )
    print(
        "Conta proprietária: "
        + ("configurada" if settings.google_owner_email else "não configurada")
    )
    try:
        endpoint = ensure_agent_configured(allow_local_http=True)
        transport = "HTTPS" if endpoint.scheme == "https" else "HTTP local de desenvolvimento"
        print(f"Agente: configurado com {transport}. Conexão ainda não testada.")
    except AnalysisServiceError as exc:
        print(f"Agente indisponível. {exc}")
    print("LinkdAPI: " + ("configurada" if settings.linkdapi_key else "sem chave"))
    print("Supabase: " + ("configurado" if settings.supabase_enabled else "armazenamento local"))
    script_dir = Path(os.getenv("SCRIPTLATTES_DIR") or BASE_DIR / "integrations/scriptLattes")
    print(
        "ScriptLattes: "
        + ("encontrado" if (script_dir / "scriptLattes.py").is_file() else "não encontrado")
    )

    if not args.testar_agente:
        return 0

    student = {
        "name": "Pessoa Teste (fictícia)",
        "course": "Sistemas de Informação",
        "graduation_year": "2022",
    }
    sources = {
        "LinkedIn": {
            "observacao": "Dados fictícios para teste; nenhum perfil real foi consultado.",
            "experiencias": [
                {
                    "cargo": "Desenvolvedor",
                    "empresa": "Empresa Teste",
                    "periodo": "2023 até o presente",
                }
            ],
        }
    }
    try:
        result = analyze_with_agent(student, sources, allow_local_http=True)
    except (RuntimeError, ValueError) as exc:
        print(f"Falha no teste: {exc}")
        return 1
    print("Webhook respondeu e a análise segue o schema do Trajetto.")
    print(f"Nome retornado: {result['nome']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
