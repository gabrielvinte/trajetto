import copy
import json

import requests

from backend.followup import empty_answers

STUDENT = {
    "name": "Pessoa Teste",
    "course": "Sistemas de Informação",
    "graduation_year": "2022",
    "network_urls": {"LinkedIn": "https://www.linkedin.com/in/pessoa-teste"},
}
SOURCES = {
    "LinkedIn": {
        "cargo": "Desenvolvedor",
        "descricao": 'Texto com aspas: "sistemas" e acentuação.',
        "fullPositions": [
            {
                "title": "Desenvolvedor",
                "companyName": "Empresa Teste",
                "isCurrent": True,
                "start": {"year": 2023},
            }
        ],
    },
    "Lattes": {"formacao": [{"curso": "Sistemas de Informação", "ano": 2022}]},
}
ANALYSIS = {
    "nome": "Pessoa Teste",
    "respostas_acompanhamento": empty_answers(),
    "cargo_atual": "Desenvolvedor",
    "empresa_atual": "Empresa Teste",
    "localizacao": "",
    "area_atuacao": "Tecnologia",
    "situacao_profissional_atual": "Atuação profissional identificada",
    "tipo_organizacao_atual": "Privada",
    "atuacao_atual_relacao_formacao": "Relacionada",
    "formacao": "Sistemas de Informação",
    "formacoes_detectadas": [],
    "historico_profissional": [
        {
            "cargo": "Desenvolvedor",
            "empresa": "Empresa Teste",
            "periodo": "2023 até o presente",
            "duracao_aproximada": "",
            "descricao": "Desenvolvimento de sistemas",
        }
    ],
    "certificacoes": [],
    "primeiro_emprego": "Desenvolvedor",
    "ano_primeiro_emprego": 0,
    "regime_trabalho": "",
    "redes_analisadas": ["LinkedIn", "Lattes"],
    "classificacao_relacao_formacao": "Direta",
    "resumo_trajetoria": "Atua como desenvolvedor.",
    "insercao_profissional": "Vínculo identificado desde 2023.",
    "relacao_graduacao_mercado": "Atuação relacionada.",
    "continuidade_formativa": "",
    "situacao_continuidade_academica": "Não identificada",
    "evidencias_relacao_formacao": ["Atuação em desenvolvimento de sistemas."],
    "conclusao_institucional": "Vínculo profissional relacionado à formação.",
    "limitacoes": [],
    "evidencias": [],
}


def response(payload=None, *, status=200, body=None):
    result = requests.Response()
    result.status_code = status
    result.encoding = "utf-8"
    result._content = (json.dumps(payload, ensure_ascii=False) if body is None else body).encode(
        "utf-8"
    )
    result._content_consumed = True
    return result


def collection():
    return {
        "sources": copy.deepcopy(SOURCES),
        "source_results": {"LinkedIn": {"encontrado": True}, "Lattes": {"encontrado": True}},
        "source_summary": {"LinkedIn": {"status": "coletado"}, "Lattes": {"status": "coletado"}},
        "networks": ["LinkedIn", "Lattes"],
        "network_urls": STUDENT["network_urls"],
    }


def authenticated_client(test_case):
    import tempfile
    from pathlib import Path

    from flask.testing import FlaskClient

    from backend import create_app

    class SignedInClient(FlaskClient):
        def open(self, *args, **kwargs):
            if kwargs.get("method", "GET").upper() not in {"GET", "HEAD", "OPTIONS"}:
                with self.session_transaction() as current:
                    token = current.get("csrf_token", "")
                kwargs["headers"] = {"X-CSRF-Token": token, **kwargs.get("headers", {})}
            return super().open(*args, **kwargs)

    directory = tempfile.TemporaryDirectory()
    test_case.addCleanup(directory.cleanup)
    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-secret",
            "AUTH_DB_PATH": Path(directory.name) / "access.sqlite3",
        }
    )
    app.test_client_class = SignedInClient
    client = app.test_client()
    store = app.extensions["access_store"]
    user_id = store.provision_owner("Proprietário Teste", "owner@example.org")
    with client.session_transaction() as session:
        session["access_token"] = store.create_session(user_id, 1)
        session["csrf_token"] = "test-csrf"
    return client
