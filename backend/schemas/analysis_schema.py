ANALYSIS_JSON_SCHEMA = {
    "name": "trajetto_analise_egresso",
    "strict": True,
    "schema": {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "nome": {"type": ["string", "null"]},
            "cargo_atual": {"type": ["string", "null"]},
            "empresa_atual": {"type": ["string", "null"]},
            "localizacao": {"type": ["string", "null"]},
            "area_atuacao": {"type": ["string", "null"]},

            "formacao": {"type": ["string", "null"]},

            "formacoes_detectadas": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "instituicao": {"type": ["string", "null"]},
                        "curso": {"type": ["string", "null"]},
                        "periodo": {"type": ["string", "null"]},
                        "descricao": {"type": ["string", "null"]},
                    },
                    "required": ["instituicao", "curso", "periodo", "descricao"],
                },
            },

            "historico_profissional": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "cargo": {"type": ["string", "null"]},
                        "empresa": {"type": ["string", "null"]},
                        "periodo": {"type": ["string", "null"]},
                        "descricao": {"type": ["string", "null"]},
                    },
                    "required": ["cargo", "empresa", "periodo", "descricao"],
                },
            },

            "certificacoes": {"type": "array", "items": {"type": "string"}},
            "tecnologias": {"type": "array", "items": {"type": "string"}},
            "competencias": {"type": "array", "items": {"type": "string"}},

            "projetos": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "nome": {"type": ["string", "null"]},
                        "descricao": {"type": ["string", "null"]},
                        "tecnologias": {"type": "array", "items": {"type": "string"}},
                        "fonte": {"type": ["string", "null"]},
                        "url": {"type": ["string", "null"]},
                    },
                    "required": ["nome", "descricao", "tecnologias", "fonte", "url"],
                },
            },

            "primeiro_emprego": {"type": ["string", "null"]},
            "ano_primeiro_emprego": {"type": ["integer", "null"]},
            "regime_trabalho": {"type": ["string", "null"]},
            "redes_analisadas": {"type": "array", "items": {"type": "string"}},

            "aderencia_formacao": {"type": ["string", "null"]},
            "resumo_executivo": {"type": ["string", "null"]},
            "impacto_descritivo": {"type": ["string", "null"]},
            "conclusoes": {"type": ["string", "null"]},
            "insights": {"type": "array", "items": {"type": "string"}},
            "sinais_progressao": {"type": "array", "items": {"type": "string"}},
            "limitacoes": {"type": "array", "items": {"type": "string"}},

            "evidencias": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "fonte": {"type": ["string", "null"]},
                        "campo": {"type": ["string", "null"]},
                        "descricao": {"type": ["string", "null"]},
                    },
                    "required": ["fonte", "campo", "descricao"],
                },
            },
        },
        "required": [
            "nome",
            "cargo_atual",
            "empresa_atual",
            "localizacao",
            "area_atuacao",
            "formacao",
            "formacoes_detectadas",
            "historico_profissional",
            "certificacoes",
            "tecnologias",
            "competencias",
            "projetos",
            "primeiro_emprego",
            "ano_primeiro_emprego",
            "regime_trabalho",
            "redes_analisadas",
            "aderencia_formacao",
            "resumo_executivo",
            "impacto_descritivo",
            "conclusoes",
            "insights",
            "sinais_progressao",
            "limitacoes",
            "evidencias",
        ],
    },
}