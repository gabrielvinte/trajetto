ANALYSIS_UNAVAILABLE = "O serviço de análise está indisponível no momento."


class AnalysisValidationError(ValueError):
    """Diagnóstico composto apenas de nomes do schema, nunca de valores do perfil."""

    def __init__(self, field: str, rule: str, missing_fields: tuple[str, ...] = ()):
        self.field = field
        self.rule = rule
        self.missing_fields = missing_fields
        missing = f" Campos ausentes: {', '.join(missing_fields)}." if missing_fields else ""
        super().__init__(
            f"A análise do agente não segue o schema esperado (campo: {field}; regra: {rule}).{missing}"
        )


class AnalysisServiceError(RuntimeError):
    def __init__(self, detail: str, public_message: str):
        super().__init__(detail)
        self.public_message = public_message


def analysis_error(error: Exception) -> str:
    if isinstance(error, AnalysisValidationError):
        return str(error)
    if isinstance(error, AnalysisServiceError):
        return error.public_message
    detail = str(error).casefold()
    if "nenhuma das fontes" in detail or "nenhuma fonte pública" in detail:
        return "Não foi possível consultar os perfis informados. Confira os links do egresso e tente novamente."
    if "tempo" in detail or "timeout" in detail:
        return "A consulta demorou mais que o esperado. Tente novamente em alguns minutos."
    if "configure" in detail or "autenticação" in detail or "credencial" in detail:
        return ANALYSIS_UNAVAILABLE
    if "limite" in detail or "crédito" in detail:
        return "O serviço atingiu o limite de consultas. Tente novamente mais tarde."
    return "Não foi possível concluir a análise. Tente iniciar uma nova análise."
